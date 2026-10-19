"""Esquema relacional (SQLAlchemy 2). Refleja el modelo ER de la documentacion (Paso 1, v3).

Privacidad: NO hay campos de identidad (nombre, DNI, etc.). Solo codigos anonimos P001..P135.
La tabla puente pathology_exercise modela la relacion N:M (p. ej. propiocepcion aplica a varias patologias).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Table,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


pathology_exercise = Table(
    "pathology_exercise",
    Base.metadata,
    Column("pathology_code", ForeignKey("pathologies.code"), primary_key=True),
    Column("exercise_code", ForeignKey("exercise_protocols.code"), primary_key=True),
)


class Pathology(Base):
    __tablename__ = "pathologies"
    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    in_beta: Mapped[bool] = mapped_column(Boolean, default=False)
    exercises: Mapped[list[ExerciseProtocol]] = relationship(
        secondary=pathology_exercise, back_populates="pathologies"
    )


class ExerciseProtocol(Base):
    __tablename__ = "exercise_protocols"
    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    implemented: Mapped[bool] = mapped_column(Boolean, default=False)
    pathologies: Mapped[list[Pathology]] = relationship(
        secondary=pathology_exercise, back_populates="exercises"
    )
    error_rules: Mapped[list[ErrorRule]] = relationship(back_populates="exercise")


class ErrorRule(Base):
    __tablename__ = "error_rules"
    code: Mapped[str] = mapped_column(String(64), primary_key=True)
    exercise_code: Mapped[str] = mapped_column(ForeignKey("exercise_protocols.code"), primary_key=True)
    name: Mapped[str] = mapped_column(String(160))
    view: Mapped[str] = mapped_column(String(16))          # frente | lateral | ambas
    feature: Mapped[str] = mapped_column(String(64))
    comparator: Mapped[str] = mapped_column(String(2))     # < | >
    threshold: Mapped[float | None] = mapped_column(Float, nullable=True)  # NULL hasta validar
    status: Mapped[str] = mapped_column(String(32), default="pendiente_validacion")
    exercise: Mapped[ExerciseProtocol] = relationship(back_populates="error_rules")


class Participant(Base):
    __tablename__ = "participants"
    code: Mapped[str] = mapped_column(String(8), primary_key=True)            # P001..P135
    pathology_code: Mapped[str | None] = mapped_column(ForeignKey("pathologies.code"), nullable=True)
    split: Mapped[str | None] = mapped_column(String(8), nullable=True)       # train | val | test
    sessions: Mapped[list[SessionRecord]] = relationship(back_populates="participant")


class SessionRecord(Base):
    __tablename__ = "sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    participant_code: Mapped[str] = mapped_column(ForeignKey("participants.code"))
    exercise_code: Mapped[str | None] = mapped_column(ForeignKey("exercise_protocols.code"), nullable=True)
    source: Mapped[str] = mapped_column(String(8), default="replay")          # live | replay
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    participant: Mapped[Participant] = relationship(back_populates="sessions")
    captures: Mapped[list[Capture]] = relationship(back_populates="session", cascade="all, delete-orphan")
    __table_args__ = (UniqueConstraint("participant_code", "exercise_code", "id"),)


class Capture(Base):
    __tablename__ = "captures"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id"))
    sha256: Mapped[str] = mapped_column(String(64), unique=True)              # CSV inmutable
    source_file: Mapped[str] = mapped_column(String(256))
    view: Mapped[str] = mapped_column(String(8))
    view_index: Mapped[int] = mapped_column(Integer, default=1)
    take: Mapped[int] = mapped_column(Integer, default=1)
    near_side: Mapped[str | None] = mapped_column(String(8), nullable=True)
    n_frames: Mapped[int] = mapped_column(Integer)
    fps: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(16))                          # accepted | rejected
    pct_invalid_relevant: Mapped[float | None] = mapped_column(Float, nullable=True)
    pct_low_conf_relevant: Mapped[float | None] = mapped_column(Float, nullable=True)
    rejection_reasons: Mapped[list | None] = mapped_column(JSON, nullable=True)
    quality_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    up_vector: Mapped[list | None] = mapped_column(JSON, nullable=True)
    config_sha256: Mapped[str] = mapped_column(String(64))
    processed_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    session: Mapped[SessionRecord] = relationship(back_populates="captures")
    repetitions: Mapped[list[Repetition]] = relationship(back_populates="capture", cascade="all, delete-orphan")


class Repetition(Base):
    __tablename__ = "repetitions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    capture_id: Mapped[int] = mapped_column(ForeignKey("captures.id"))
    index: Mapped[int] = mapped_column(Integer)
    frame_start: Mapped[int] = mapped_column(Integer)
    frame_end: Mapped[int] = mapped_column(Integer)
    truncated: Mapped[bool] = mapped_column(Boolean, default=False)
    peak_flexion_deg: Mapped[float] = mapped_column(Float)
    duration_s: Mapped[float] = mapped_column(Float)
    features_json: Mapped[dict] = mapped_column(JSON)
    capture: Mapped[Capture] = relationship(back_populates="repetitions")
    labels: Mapped[list[ExpertLabel]] = relationship(back_populates="repetition", cascade="all, delete-orphan")
    predictions: Mapped[list[Prediction]] = relationship(back_populates="repetition", cascade="all, delete-orphan")
    __table_args__ = (UniqueConstraint("capture_id", "index"),)


class ExpertLabel(Base):
    """Etiqueta N3 (referencia). Se registra SIN mostrar la prediccion del sistema (evaluacion ciega)."""
    __tablename__ = "expert_labels"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    repetition_id: Mapped[int] = mapped_column(ForeignKey("repetitions.id"))
    evaluator_code: Mapped[str] = mapped_column(String(16))                   # F01, F02...
    label: Mapped[str] = mapped_column(String(12))                           # correcto | incorrecto
    error_codes: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    repetition: Mapped[Repetition] = relationship(back_populates="labels")
    __table_args__ = (UniqueConstraint("repetition_id", "evaluator_code"),)


class ModelVersion(Base):
    __tablename__ = "model_versions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    algorithm: Mapped[str] = mapped_column(String(32))                       # rules | RF | SVM | KNN | LR | DT
    params_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    trained_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    artifact_path: Mapped[str | None] = mapped_column(String(512), nullable=True)


class Prediction(Base):
    __tablename__ = "predictions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    repetition_id: Mapped[int] = mapped_column(ForeignKey("repetitions.id"))
    model_version_id: Mapped[int] = mapped_column(ForeignKey("model_versions.id"))
    origin: Mapped[str] = mapped_column(String(8))                           # rules | ml
    label: Mapped[str] = mapped_column(String(12))
    error_codes: Mapped[list | None] = mapped_column(JSON, nullable=True)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    repetition: Mapped[Repetition] = relationship(back_populates="predictions")
    latency: Mapped[LatencyLog | None] = relationship(back_populates="prediction", uselist=False)


class LatencyLog(Base):
    __tablename__ = "latency_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prediction_id: Mapped[int | None] = mapped_column(ForeignKey("predictions.id"), nullable=True)
    ms_frame: Mapped[float | None] = mapped_column(Float, nullable=True)
    ms_classification: Mapped[float | None] = mapped_column(Float, nullable=True)
    prediction: Mapped[Prediction | None] = relationship(back_populates="latency")
