from datetime import date

import streamlit as st

from app.memory.service import (
    behavior_memory_to_node,
    create_memory_edges,
    extract_behavior_memories,
    retrieve_personal_memory,
    upsert_memory_to_chroma,
)
from app.db.repository import delete_personal_memory, export_user_data, load_behavior_memories
from app.db.session import SessionLocal
from app.schemas.memory import ProgressLog
from app.ui.auth import current_user_id, require_auth
from app.ui.theme import app_language, apply_theme, load_json, metric_card, page_header, pills


st.set_page_config(page_title="ViceMe Memory", page_icon="VM", layout="wide")
apply_theme()
require_auth()

if app_language() == "RU":
    page_header("Личная память", "Память", "Покажите, как progress logs превращаются в привычки, связи и персональный контекст для будущих планов.")
else:
    page_header("Personal memory layer", "Memory", "Show how progress logs become behavior memories, graph nodes, graph edges, and retrieved personal context for future plans.")


MEMORY_GRAPH = """
digraph MemoryGraph {
    graph [
        rankdir=LR,
        bgcolor="transparent",
        splines=true,
        nodesep=0.75,
        ranksep=1.05,
        size="12,5"
    ];

    node [
        shape=box,
        style="rounded,filled",
        color="#cfd9e5",
        fillcolor="#ffffff",
        fontname="Inter",
        fontsize=16,
        fontcolor="#15202b",
        margin="0.24,0.14",
        height=0.52
    ];

    edge [
        color="#8a98aa",
        fontname="Inter",
        fontsize=12,
        fontcolor="#637083",
        arrowsize=0.8
    ];

    User [label="User Profile", fillcolor="#eef4ff", color="#8fb3ff"];
    Goals [label="Goals Memory", fillcolor="#f5fff7", color="#82d899"];
    Schedule [label="Life Schedule", fillcolor="#fff8eb", color="#e8b35c"];
    Feedback [label="Feedback Loop", fillcolor="#fff1f1", color="#f09a9a"];
    Knowledge [label="RAG Knowledge", fillcolor="#f3efff", color="#b7a1ff"];
    AgentTrace [label="Agent Traces", fillcolor="#eef9f7", color="#79d0c5"];
    Plan [label="Personal Plan", fillcolor="#ffffff", color="#2563eb"];
    NextPlan [label="Next Iteration", fillcolor="#ffffff", color="#0f9f8f"];

    User -> Goals [label="preferences"];
    User -> Schedule [label="constraints"];
    Goals -> Plan [label="target"];
    Schedule -> Plan [label="capacity"];
    Knowledge -> Plan [label="methods"];
    Plan -> Feedback [label="check-in"];
    Feedback -> NextPlan [label="adjust"];
    AgentTrace -> NextPlan [label="explain"];
    NextPlan -> Goals [label="update"];
}
"""


LIFE_TREE = """
digraph LifeTree {
    graph [
        rankdir=TB,
        bgcolor="transparent",
        splines=ortho,
        nodesep=0.8,
        ranksep=0.95,
        size="11,7"
    ];

    node [
        shape=box,
        style="rounded,filled",
        color="#cfd9e5",
        fillcolor="#ffffff",
        fontname="Inter",
        fontsize=16,
        fontcolor="#15202b",
        margin="0.24,0.14",
        height=0.52
    ];

    edge [
        color="#8a98aa",
        arrowsize=0.75
    ];

    Root [label="Life Vision", fillcolor="#eef4ff", color="#2563eb"];
    Identity [label="Identity", fillcolor="#eef9f7", color="#0f9f8f"];
    Health [label="Health", fillcolor="#f5fff7", color="#2f9e44"];
    Learning [label="Learning", fillcolor="#f3efff", color="#7c5cff"];
    Career [label="Career", fillcolor="#fff8eb", color="#c77803"];
    Relationships [label="Relationships", fillcolor="#fff1f1", color="#d14343"];
    Recovery [label="Recovery", fillcolor="#edf6f5", color="#0f9f8f"];

    Root -> Identity;
    Root -> Health;
    Root -> Learning;
    Root -> Career;
    Root -> Relationships;
    Root -> Recovery;

    Identity -> Values [label="", color="#9aa8b8"];
    Identity -> Habits [label="", color="#9aa8b8"];
    Health -> Sleep [label="", color="#9aa8b8"];
    Health -> Movement [label="", color="#9aa8b8"];
    Learning -> Courses [label="", color="#9aa8b8"];
    Learning -> Practice [label="", color="#9aa8b8"];
    Career -> Projects [label="", color="#9aa8b8"];
    Career -> Portfolio [label="", color="#9aa8b8"];
    Relationships -> Family [label="", color="#9aa8b8"];
    Relationships -> Friends [label="", color="#9aa8b8"];
    Recovery -> Rest [label="", color="#9aa8b8"];
    Recovery -> Reflection [label="", color="#9aa8b8"];

    Values [label="Values"];
    Habits [label="Habits"];
    Sleep [label="Sleep"];
    Movement [label="Movement"];
    Courses [label="Courses"];
    Practice [label="Practice"];
    Projects [label="Projects"];
    Portfolio [label="Portfolio"];
    Family [label="Family"];
    Friends [label="Friends"];
    Rest [label="Rest"];
    Reflection [label="Reflection"];
}
"""


def _demo_progress_logs() -> list[ProgressLog]:
    user_id = current_user_id() or "streamlit-demo-user"
    stored_logs = load_json("data/mock_progress.json", [])
    logs = [
        ProgressLog(
            user_id=user_id,
            date=date(2026, 5, 12),
            completed_tasks=["minimum review"],
            missed_tasks=["normal study", "practice questions"],
            energy_score=2,
            mood="tired",
            stress_score=4,
            sleep_quality=2,
            notes="Low energy after work; missed normal study block.",
        )
    ]
    for index, item in enumerate(stored_logs, start=1):
        logs.append(
            ProgressLog(
                user_id=user_id,
                date=date(2026, 5, 12),
                completed_tasks=[item.get("note", "progress check-in")],
                missed_tasks=[],
                energy_score=max(1, min(5, int(item.get("rating", 3)))),
                mood="steady",
                stress_score=2,
                sleep_quality=3,
                notes=item.get("goal_title", f"Progress log {index}"),
            )
        )
    return logs


def _memory_payload() -> dict:
    logs = _demo_progress_logs()
    memories = []
    for log in logs:
        memories.extend(extract_behavior_memories(log))
    nodes = [behavior_memory_to_node(memory) for memory in memories]
    edges = create_memory_edges(memories)
    chroma_records = [upsert_memory_to_chroma(memory) for memory in memories]
    retrieved = retrieve_personal_memory("low energy missed study task after work", top_k=3)
    return {
        "logs": logs,
        "memories": memories,
        "nodes": nodes,
        "edges": edges,
        "chroma_records": chroma_records,
        "retrieved": retrieved,
    }


st.subheader("Memory summary")
sum1, sum2, sum3, sum4 = st.columns(4)
with sum1:
    metric_card("Nodes", "8", "Core memory graph")
with sum2:
    metric_card("Feedback loop", "Closed", "Check-ins feed next plan")
with sum3:
    metric_card("Last updated", "Today", "Demo memory refreshed")
with sum4:
    metric_card("Used by", "Planning Agent", "Next plan behavior")

learn_col, affect_col = st.columns(2)
with learn_col:
    st.subheader("What memory learned")
    learned = [
        "User prefers short planning sessions.",
        "Morning focus is the strongest planning signal.",
        "Low energy increases the chance of missed evening tasks.",
        "Recovery blocks improve plan adherence.",
    ]
    for item in learned:
        st.markdown(f"- {item}")
with affect_col:
    st.subheader("How memory affects next plan")
    affects = [
        "Avoid heavy tasks late in the evening.",
        "Prefer 35-minute focus sessions.",
        "Add recovery block after work.",
        "Use habit-stacking principles from knowledge retrieval.",
    ]
    for item in affects:
        st.markdown(f"- {item}")

st.markdown(
    """
    <div class="vm-soft-panel">
        <div class="vm-card-title">Feedback loop status: Closed</div>
        <div class="vm-card-note">
            Daily check-ins are converted into memory observations. Memory observations are reused by the Planning Agent when generating the next plan.
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)


memory_tab, tree_tab, personal_tab = st.tabs(["Memory Graph", "Life Tree", "Personal Memory"])

with memory_tab:
    top_left, top_right = st.columns([1.35, 1])
    with top_left:
        st.subheader("System memory map")
        st.graphviz_chart(MEMORY_GRAPH, use_container_width=True)
    with top_right:
        metric_card("Memory nodes", "8", "Profile, goals, schedule, knowledge, traces")
        st.write("")
        metric_card("Feedback route", "Closed", "Progress feeds the next iteration")
        pills(["Profile", "Goals", "Schedule", "RAG", "Reflection"])

    st.subheader("Memory nodes")
    node_rows = [
        ("Profile", "User baseline, energy rhythm, preferences"),
        ("Goals", "Current objective and success criteria"),
        ("Schedule", "Free windows and fixed commitments"),
        ("Reflection", "Completed/missed tasks, mood, energy, stress"),
        ("Knowledge", "Planning principles retrieved from knowledge base"),
        ("Plan", "Generated daily/weekly plan"),
    ]
    for name, description in node_rows:
        st.markdown(f"- **{name}**: {description}")

    with st.expander("Developer details: DOT source"):
        st.code(MEMORY_GRAPH, language="dot")

with tree_tab:
    top_left, top_right = st.columns([1.35, 1])
    with top_left:
        st.subheader("Life area tree")
        st.graphviz_chart(LIFE_TREE, use_container_width=True)
    with top_right:
        metric_card("Life areas", "6", "Core branches for long-term planning")
        st.write("")
        metric_card("Planning depth", "2 levels", "Vision, branches, concrete leaves")
        pills(["Identity", "Health", "Learning", "Career", "Relationships", "Recovery"])

    with st.expander("Developer details: DOT source"):
        st.code(LIFE_TREE, language="dot")

with personal_tab:
    payload = _memory_payload()
    logs = payload["logs"]
    memories = payload["memories"]
    nodes = payload["nodes"]
    edges = payload["edges"]
    retrieved = payload["retrieved"]
    db_memories = []
    active_user_id = current_user_id()
    if active_user_id:
        db = SessionLocal()
        try:
            db_memories = load_behavior_memories(db, active_user_id)
        finally:
            db.close()

    st.subheader("Data controls")
    control_left, control_right = st.columns(2)
    with control_left:
        if active_user_id and st.button("Delete personal memory", use_container_width=True):
            db = SessionLocal()
            try:
                counts = delete_personal_memory(db, active_user_id)
            finally:
                db.close()
            st.success(f"Personal memory deleted: {counts}")
            st.rerun()
    with control_right:
        if active_user_id:
            db = SessionLocal()
            try:
                export_payload = export_user_data(db, active_user_id)
            finally:
                db.close()
            st.download_button(
                "Export user data",
                data=__import__("json").dumps(export_payload, indent=2, ensure_ascii=False),
                file_name="viceme_user_data_export.json",
                mime="application/json",
                use_container_width=True,
            )

    stat1, stat2, stat3, stat4 = st.columns(4)
    with stat1:
        metric_card("Progress logs", str(len(logs)), "Latest check-ins")
    with stat2:
        metric_card("Behavior memories", str(len(memories)), "Extracted from logs")
    with stat3:
        metric_card("Memory nodes", str(len(nodes)), "Graph vertices")
    with stat4:
        metric_card("Memory edges", str(len(edges)), "Graph relations")

    st.subheader("Example pattern")
    st.markdown(
        """
        <div class="vm-card">
            <div class="vm-card-title">Observed behavior pattern</div>
            <div class="vm-card-value" style="font-size:1.2rem;">low energy -> missed task</div>
            <div class="vm-card-note">
                When energy_score <= 2 and missed_tasks are present, ViceMe stores a personal memory:
                "User often misses study tasks after work when energy_score <= 2."
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    left, right = st.columns([1.15, 1])
    with left:
        st.subheader("Latest progress logs")
        for log in logs:
            st.markdown(
                f"""
                <div class="vm-plan-step">
                    <strong>{log.date.isoformat()} | energy {log.energy_score}/5 | {log.mood}</strong><br>
                    <span class="vm-card-note">Completed: {", ".join(log.completed_tasks) or "none"}</span><br>
                    <span class="vm-card-note">Missed: {", ".join(log.missed_tasks) or "none"}</span><br>
                    <span class="vm-card-note">{log.notes}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.subheader("Behavior memories")
        for memory in memories:
            st.markdown(
                f"""
                <div class="vm-plan-step">
                    <strong>{memory.category} | confidence {memory.confidence:.0%}</strong><br>
                    <span class="vm-card-note">{memory.observation}</span><br>
                    <span class="vm-card-note">source: {memory.source}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with right:
        if db_memories:
            st.subheader("Loaded DB memories")
            for record in db_memories[:5]:
                st.markdown(
                    f"""
                    <div class="vm-plan-step">
                        <strong>{record.category} | {record.confidence}%</strong><br>
                        <span class="vm-card-note">{record.observation}</span><br>
                        <span class="vm-card-note">memory #{record.id} | user_id={record.user_id}</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        st.subheader("Retrieved personal memory")
        for item in retrieved:
            st.markdown(
                f"""
                <div class="vm-plan-step">
                    <strong>{item.get("source", "personal_memory")} | score {float(item.get("score", 0)):.2f}</strong><br>
                    <span class="vm-card-note">{item.get("text", "")}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.subheader("Memory nodes")
        for node in nodes:
            st.markdown(
                f"- **{node.type}** `{node.id}`<br>{node.text}",
                unsafe_allow_html=True,
            )

        st.subheader("Memory edges")
        if edges:
            for edge in edges:
                st.markdown(
                    f"- `{edge.source_node_id}` -> `{edge.target_node_id}` | **{edge.relation_type}** | {edge.confidence:.0%}"
                )
        else:
            st.info("No multi-memory graph edge was inferred for this sample.")

    with st.expander("Developer details: personal memory payload"):
        st.json(
            {
                "progress_logs": [log.model_dump(mode="json") for log in logs],
                "behavior_memories": [memory.model_dump(mode="json") for memory in memories],
                "memory_nodes": [node.model_dump(mode="json") for node in nodes],
                "memory_edges": [edge.model_dump(mode="json") for edge in edges],
                "retrieved_personal_memory": retrieved,
                "chroma_records": payload["chroma_records"],
                "loaded_db_memories": [
                    {
                        "id": record.id,
                        "user_id": record.user_id,
                        "category": record.category,
                        "confidence": record.confidence,
                        "observation": record.observation,
                    }
                    for record in db_memories
                ],
            }
        )
