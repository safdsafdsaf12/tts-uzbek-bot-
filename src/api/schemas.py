from pydantic import BaseModel, Field


class TTSCreateRequest(BaseModel):
    user_id: int
    text: str = Field(min_length=1, max_length=2000)
    voice: str | None = None
    speed: float | None = Field(default=None, ge=0.5, le=2.0)
    pitch: float | None = Field(default=None, ge=0.8, le=1.2)


class TTSCreateResponse(BaseModel):
    job_id: str


class TTSStatusResponse(BaseModel):
    job_id: str
    status: str
    error: str | None = None
    files: dict[str, str] = Field(default_factory=dict)


class SettingsResponse(BaseModel):
    user_id: int
    voice: str
    speed: float
    pitch: float


class SettingsUpdateRequest(BaseModel):
    voice: str | None = None
    speed: float | None = Field(default=None, ge=0.5, le=2.0)
    pitch: float | None = Field(default=None, ge=0.8, le=1.2)


class HistoryItem(BaseModel):
    job_id: str
    status: str
    created_at: str
    files: dict[str, str] = Field(default_factory=dict)


class HistoryResponse(BaseModel):
    items: list[HistoryItem]
