from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String, Text, Time, func
from sqlalchemy.orm import declarative_base


Base = declarative_base()


class UserRecord(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String(240), nullable=False, unique=True, index=True)
    password_hash = Column(String(160), nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class ProfileRecord(Base):
    __tablename__ = "user_profiles"

    id = Column(Integer, primary_key=True)
    user_id = Column(String(80), nullable=True, index=True)
    display_name = Column(String(120), nullable=False)
    age = Column(Integer, nullable=False)
    city = Column(String(120), nullable=False)
    timezone = Column(String(80), nullable=False)
    occupation = Column(String(160), nullable=False)
    work_status = Column(String(80), nullable=False)
    profile_json = Column(JSON, nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class GoalRecord(Base):
    __tablename__ = "goals"

    id = Column(Integer, primary_key=True)
    user_id = Column(String(80), nullable=True, index=True)
    title = Column(String(200), nullable=False)
    payload = Column(JSON, nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class LifeScheduleRecord(Base):
    __tablename__ = "life_schedules"

    id = Column(Integer, primary_key=True)
    user_id = Column(String(80), nullable=False, index=True)
    schedule_name = Column(String(120), nullable=False)
    timezone = Column(String(80), nullable=False)
    blocks_json = Column(JSON, nullable=False)
    metrics_json = Column(JSON, nullable=False)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())


class ScheduleBlockRecord(Base):
    __tablename__ = "schedule_blocks"

    id = Column(Integer, primary_key=True)
    life_schedule_id = Column(Integer, ForeignKey("life_schedules.id"), nullable=False, index=True)
    title = Column(String(160), nullable=False)
    category = Column(String(40), nullable=False)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    is_fixed = Column(Boolean, nullable=False, default=True)
    energy_level = Column(Integer, nullable=True)
    location = Column(String(160), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())


class FeedbackRecord(Base):
    __tablename__ = "feedback"

    id = Column(Integer, primary_key=True)
    user_id = Column(String(80), nullable=True, index=True)
    goal_title = Column(String(200), nullable=False)
    payload = Column(JSON, nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class ProgressLogRecord(Base):
    __tablename__ = "progress_logs"

    id = Column(Integer, primary_key=True)
    user_id = Column(String(80), nullable=False, index=True)
    date = Column(String(20), nullable=False, index=True)
    completed_tasks = Column(JSON, nullable=False)
    missed_tasks = Column(JSON, nullable=False)
    energy_score = Column(Integer, nullable=False)
    mood = Column(String(80), nullable=False)
    stress_score = Column(Integer, nullable=False)
    sleep_quality = Column(Integer, nullable=False)
    notes = Column(Text, nullable=False, default="")
    source = Column(String(120), nullable=False, default="manual")
    payload = Column(JSON, nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class BehaviorMemoryRecord(Base):
    __tablename__ = "behavior_memories"

    id = Column(Integer, primary_key=True)
    user_id = Column(String(80), nullable=False, index=True)
    observation = Column(Text, nullable=False)
    category = Column(String(40), nullable=False)
    confidence = Column(Integer, nullable=False)
    source = Column(String(120), nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class MemoryNodeRecord(Base):
    __tablename__ = "memory_nodes"

    id = Column(String(120), primary_key=True)
    user_id = Column(String(80), nullable=False, index=True)
    type = Column(String(40), nullable=False)
    text = Column(Text, nullable=False)
    confidence = Column(Integer, nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class MemoryEdgeRecord(Base):
    __tablename__ = "memory_edges"

    id = Column(Integer, primary_key=True)
    source_node_id = Column(String(120), ForeignKey("memory_nodes.id"), nullable=False, index=True)
    target_node_id = Column(String(120), ForeignKey("memory_nodes.id"), nullable=False, index=True)
    relation_type = Column(String(40), nullable=False)
    confidence = Column(Integer, nullable=False)
    created_at = Column(DateTime, server_default=func.now())


class TraceRecord(Base):
    __tablename__ = "agent_traces"

    id = Column(Integer, primary_key=True)
    agent_name = Column(String(80), nullable=False)
    trigger_type = Column(String(80), nullable=True)
    input_summary = Column(Text, nullable=False)
    output_summary = Column(Text, nullable=False)
    latency_ms = Column(Integer, nullable=False, default=0)
    status = Column(String(40), nullable=False, default="success")
    error = Column(Text, nullable=True)
    tokens_estimated = Column(Integer, nullable=False, default=0)
    llm_used = Column(Boolean, nullable=False, default=False)
    llm_provider = Column(String(80), nullable=True)
    llm_model = Column(String(120), nullable=True)
    llm_latency_ms = Column(Integer, nullable=False, default=0)
    llm_prompt_preview = Column(Text, nullable=False, default="")
    llm_response_preview = Column(Text, nullable=False, default="")
    llm_fallback_used = Column(Boolean, nullable=False, default=False)
    llm_error = Column(Text, nullable=True)
    cache_hit = Column(Boolean, nullable=False, default=False)
    cache_miss = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, server_default=func.now())


class RunMetricRecord(Base):
    __tablename__ = "run_metrics"

    id = Column(Integer, primary_key=True)
    request_id = Column(String(120), nullable=False, index=True)
    flow_name = Column(String(80), nullable=False, index=True)
    started_at = Column(DateTime, nullable=False)
    finished_at = Column(DateTime, nullable=False)
    duration_ms = Column(Integer, nullable=False, default=0)
    status = Column(String(40), nullable=False, default="success")
    agent_count = Column(Integer, nullable=False, default=0)
    llm_call_count = Column(Integer, nullable=False, default=0)
    tokens_estimated = Column(Integer, nullable=False, default=0)
    fallback_count = Column(Integer, nullable=False, default=0)
    error_count = Column(Integer, nullable=False, default=0)
    cache_hit_count = Column(Integer, nullable=False, default=0)
    cache_miss_count = Column(Integer, nullable=False, default=0)
    resource_snapshot = Column(JSON, nullable=False, default=dict)
    created_at = Column(DateTime, server_default=func.now())


class ResponseFeedbackRecord(Base):
    __tablename__ = "response_feedback"

    id = Column(Integer, primary_key=True)
    request_id = Column(String(120), nullable=False, index=True)
    plan_id = Column(Integer, nullable=True, index=True)
    rating = Column(Integer, nullable=False)
    usefulness_score = Column(Integer, nullable=False)
    realism_score = Column(Integer, nullable=False)
    comment = Column(Text, nullable=False, default="")
    created_at = Column(DateTime, server_default=func.now())


class ConsentRecord(Base):
    __tablename__ = "consents"

    id = Column(Integer, primary_key=True)
    user_id = Column(String(80), nullable=False, index=True)
    consent_type = Column(String(120), nullable=False, index=True)
    granted = Column(Boolean, nullable=False, default=False)
    timestamp = Column(DateTime, nullable=False)
    created_at = Column(DateTime, server_default=func.now())
