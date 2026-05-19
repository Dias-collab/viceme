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


def _t(en: str, ru: str) -> str:
    return ru if app_language() == "RU" else en


if app_language() == "RU":
    page_header("Личная память", "Память", "Как progress logs превращаются в поведенческую память, граф связей и персональный контекст для будущих планов.")
else:
    page_header("Personal memory layer", "Memory", "How progress logs become behavior memories, graph nodes, edges, and retrieved personal context for future plans.")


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


# ── Summary row ────────────────────────────────────────────────────────────────
st.subheader(_t("Memory summary", "Сводка памяти"))
sum1, sum2, sum3, sum4 = st.columns(4)
with sum1:
    metric_card(_t("Nodes", "Узлы"), "8", _t("Core memory graph", "Ядро графа памяти"))
with sum2:
    metric_card(_t("Feedback loop", "Петля обратной связи"), _t("Closed", "Замкнута"), _t("Check-ins feed next plan", "Чек-ины питают следующий план"))
with sum3:
    metric_card(_t("Last updated", "Обновлено"), _t("Today", "Сегодня"), _t("Demo memory refreshed", "Demo-память обновлена"))
with sum4:
    metric_card(_t("Used by", "Используется"), _t("Planning Agent", "Planning Agent"), _t("Next plan behavior", "Поведение следующего плана"))

learn_col, affect_col = st.columns(2)
with learn_col:
    st.subheader(_t("What memory learned", "Что узнала память"))
    learned = [
        _t("User prefers short planning sessions.", "Пользователь предпочитает короткие сессии планирования."),
        _t("Morning focus is the strongest planning signal.", "Утренний фокус — самый сильный сигнал планирования."),
        _t("Low energy increases the chance of missed evening tasks.", "Низкая энергия увеличивает риск пропуска вечерних задач."),
        _t("Recovery blocks improve plan adherence.", "Блоки восстановления улучшают следование плану."),
    ]
    for item in learned:
        st.markdown(f"- {item}")

with affect_col:
    st.subheader(_t("How memory affects next plan", "Как память влияет на следующий план"))
    affects = [
        _t("Avoid heavy tasks late in the evening.", "Избегать тяжёлых задач поздно вечером."),
        _t("Prefer 35-minute focus sessions.", "Предпочитать 35-минутные фокус-сессии."),
        _t("Add recovery block after work.", "Добавлять блок восстановления после работы."),
        _t("Use habit-stacking principles from knowledge retrieval.", "Использовать принципы habit-stacking из базы знаний."),
    ]
    for item in affects:
        st.markdown(f"- {item}")

st.markdown(
    f"""
    <div class="vm-soft-panel">
        <div class="vm-card-title">{_t("Feedback loop status: Closed", "Статус петли обратной связи: замкнута")}</div>
        <div class="vm-card-note">
            {_t(
                "Daily check-ins are converted into memory observations. Memory observations are reused by the Planning Agent when generating the next plan.",
                "Ежедневные чек-ины преобразуются в наблюдения памяти. Наблюдения повторно используются Planning Agent при генерации следующего плана."
            )}
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)


# ── Tabs ───────────────────────────────────────────────────────────────────────
memory_tab, tree_tab, personal_tab = st.tabs([
    _t("Memory Graph", "Граф памяти"),
    _t("Life Tree", "Дерево жизни"),
    _t("Personal Memory", "Личная память"),
])

with memory_tab:
    top_left, top_right = st.columns([1.35, 1])
    with top_left:
        st.subheader(_t("System memory map", "Карта системной памяти"))
        st.graphviz_chart(MEMORY_GRAPH, use_container_width=True)
    with top_right:
        metric_card(_t("Memory nodes", "Узлы памяти"), "8", _t("Profile, goals, schedule, knowledge, traces", "Профиль, цели, расписание, знания, трассировки"))
        st.write("")
        metric_card(_t("Feedback route", "Маршрут обратной связи"), _t("Closed", "Замкнут"), _t("Progress feeds the next iteration", "Прогресс питает следующую итерацию"))
        pills(["Profile", "Goals", "Schedule", "RAG", "Reflection"])

    st.subheader(_t("Memory nodes", "Узлы памяти"))
    node_rows = [
        (_t("Profile", "Профиль"), _t("User baseline, energy rhythm, preferences", "Базовые данные пользователя, ритм энергии, предпочтения")),
        (_t("Goals", "Цели"), _t("Current objective and success criteria", "Текущая цель и критерии успеха")),
        (_t("Schedule", "Расписание"), _t("Free windows and fixed commitments", "Свободные окна и фиксированные блоки")),
        (_t("Reflection", "Рефлексия"), _t("Completed/missed tasks, mood, energy, stress", "Выполненные/пропущенные задачи, настроение, энергия, стресс")),
        (_t("Knowledge", "Знания"), _t("Planning principles retrieved from knowledge base", "Принципы планирования из базы знаний")),
        (_t("Plan", "План"), _t("Generated daily/weekly plan", "Сгенерированный дневной/недельный план")),
    ]
    for name, description in node_rows:
        st.markdown(f"- **{name}**: {description}")

    with st.expander(_t("Developer details: DOT source", "Developer details: DOT-исходник")):
        st.code(MEMORY_GRAPH, language="dot")

with tree_tab:
    top_left, top_right = st.columns([1.35, 1])
    with top_left:
        st.subheader(_t("Life area tree", "Дерево сфер жизни"))
        st.graphviz_chart(LIFE_TREE, use_container_width=True)
    with top_right:
        metric_card(_t("Life areas", "Сферы жизни"), "6", _t("Core branches for long-term planning", "Ключевые ветви долгосрочного планирования"))
        st.write("")
        metric_card(_t("Planning depth", "Глубина планирования"), _t("2 levels", "2 уровня"), _t("Vision, branches, concrete leaves", "Видение, ветви, конкретные листья"))
        pills(["Identity", "Health", "Learning", "Career", "Relationships", "Recovery"])

    with st.expander(_t("Developer details: DOT source", "Developer details: DOT-исходник")):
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

    st.subheader(_t("Data controls", "Управление данными"))
    control_left, control_right = st.columns(2)
    with control_left:
        if active_user_id and st.button(_t("Delete personal memory", "Удалить личную память"), use_container_width=True):
            db = SessionLocal()
            try:
                counts = delete_personal_memory(db, active_user_id)
            finally:
                db.close()
            st.success(_t(f"Personal memory deleted: {counts}", f"Личная память удалена: {counts}"))
            st.rerun()
    with control_right:
        if active_user_id:
            db = SessionLocal()
            try:
                export_payload = export_user_data(db, active_user_id)
            finally:
                db.close()
            st.download_button(
                _t("Export user data", "Экспорт данных пользователя"),
                data=__import__("json").dumps(export_payload, indent=2, ensure_ascii=False),
                file_name="viceme_user_data_export.json",
                mime="application/json",
                use_container_width=True,
            )

    stat1, stat2, stat3, stat4 = st.columns(4)
    with stat1:
        metric_card(_t("Progress logs", "Записи прогресса"), str(len(logs)), _t("Latest check-ins", "Последние чек-ины"))
    with stat2:
        metric_card(_t("Behavior memories", "Поведенческая память"), str(len(memories)), _t("Extracted from logs", "Извлечено из записей"))
    with stat3:
        metric_card(_t("Memory nodes", "Узлы памяти"), str(len(nodes)), _t("Graph vertices", "Вершины графа"))
    with stat4:
        metric_card(_t("Memory edges", "Рёбра памяти"), str(len(edges)), _t("Graph relations", "Связи в графе"))

    st.subheader(_t("Example pattern", "Пример паттерна"))
    st.markdown(
        f"""
        <div class="vm-card">
            <div class="vm-card-title">{_t("Observed behavior pattern", "Наблюдаемый поведенческий паттерн")}</div>
            <div class="vm-card-value" style="font-size:1.2rem;">low energy → missed task</div>
            <div class="vm-card-note">
                {_t(
                    'When energy_score ≤ 2 and missed_tasks are present, ViceMe stores a personal memory: "User often misses study tasks after work when energy_score ≤ 2."',
                    'Когда energy_score ≤ 2 и есть пропущенные задачи, ViceMe сохраняет личную память: "Пользователь часто пропускает учебные задачи после работы при низкой энергии."'
                )}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    left, right = st.columns([1.15, 1])
    with left:
        st.subheader(_t("Latest progress logs", "Последние записи прогресса"))
        for log in logs:
            st.markdown(
                f"""
                <div class="vm-plan-step">
                    <strong>{log.date.isoformat()} | {_t("energy", "энергия")} {log.energy_score}/5 | {log.mood}</strong><br>
                    <span class="vm-card-note">{_t("Completed", "Выполнено")}: {", ".join(log.completed_tasks) or _t("none", "нет")}</span><br>
                    <span class="vm-card-note">{_t("Missed", "Пропущено")}: {", ".join(log.missed_tasks) or _t("none", "нет")}</span><br>
                    <span class="vm-card-note">{log.notes}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.subheader(_t("Behavior memories", "Поведенческая память"))
        for memory in memories:
            st.markdown(
                f"""
                <div class="vm-plan-step">
                    <strong>{memory.category} | {_t("confidence", "уверенность")} {memory.confidence:.0%}</strong><br>
                    <span class="vm-card-note">{memory.observation}</span><br>
                    <span class="vm-card-note">{_t("source", "источник")}: {memory.source}</span>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with right:
        if db_memories:
            st.subheader(_t("Loaded DB memories", "Загружено из БД"))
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

        st.subheader(_t("Retrieved personal memory", "Найденная личная память"))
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

        st.subheader(_t("Memory nodes", "Узлы памяти"))
        for node in nodes:
            st.markdown(
                f"- **{node.type}** `{node.id}`<br>{node.text}",
                unsafe_allow_html=True,
            )

        st.subheader(_t("Memory edges", "Рёбра памяти"))
        if edges:
            for edge in edges:
                st.markdown(
                    f"- `{edge.source_node_id}` → `{edge.target_node_id}` | **{edge.relation_type}** | {edge.confidence:.0%}"
                )
        else:
            st.info(_t("No multi-memory graph edge was inferred for this sample.", "Граф-рёбра для данной выборки не найдены."))

    with st.expander(_t("Developer details: personal memory payload", "Developer details: personal memory payload")):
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
