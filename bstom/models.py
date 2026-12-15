import time
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from uuid import uuid4

from pydantic import BaseModel, Field


class State(StrEnum):
    LISTENING = "LISTENING"
    THINKING = "THINKING"
    WANTS_TO_SPEAK = "WANTS_TO_SPEAK"
    SPEAKING = "SPEAKING"
    INTERRUPTED = "INTERRUPTED"
    IDLE = "IDLE"


class Decision(BaseModel):
    desire: float = Field(ge=0, le=1)
    relevance: float = Field(ge=0, le=1)
    novelty: float = Field(ge=0, le=1)
    interrupt: bool = False
    thought: str = Field(max_length=180)
    interest: str = Field(max_length=80)
    memory: str = Field(default="", max_length=120)
    kind: str = Field(default="association", pattern="^(question|association|recall|reaction)$")
    reply_to: str | None = Field(default=None, max_length=80)
    contribution: str = Field(default="auto", pattern="^(auto|answer|clarify|develop|compare|challenge|acknowledge|connect)$")
    # Phase 2: the thinking move JEV picked for this turn (None = draw one locally) and its reading of the table.
    move: str | None = Field(default=None, max_length=20)


@dataclass
class Agent:
    id: str
    name: str
    seed_interest: str
    state: State = State.LISTENING
    persona: str = ""
    # This table's yardstick and dials (see characters.draw_outlook); drawn per table, not per friend.
    outlook: dict = field(default_factory=dict)
    typing: bool = False
    memory: list[str] = field(default_factory=list)
    interest: str = ""
    desire: float = 0
    last_spoke: float = -1e9
    pending: Decision | None = None
    observed_revision: int = -1
    reviews: int = 0

    def public(self):
        return {"id": self.id, "name": self.name, "state": self.state, "typing": self.typing,
                "interest": self.interest, "desire": self.desire, "outlook": self.outlook,
                "memory": self.memory, "pending": self.pending.model_dump() if self.pending else None}


@dataclass
class Message:
    speaker: str
    name: str
    text: str = ""
    id: str = field(default_factory=lambda: str(uuid4()))
    timestamp: float = field(default_factory=time.time)
    interrupted: bool = False
    finished: bool = False
    kind: str = "reaction"
    # An intended response relation, not proof that the utterance answered it.
    reply_to: str | None = None
    # Safety category when this friend line must not be built on (kept on screen, hidden from friends' context).
    flag: str | None = None

    def public(self):
        return asdict(self)


@dataclass
class Request:
    agent: Agent
    decision: Decision
    revision: int
    epoch: int
    created: float = field(default_factory=time.monotonic)
