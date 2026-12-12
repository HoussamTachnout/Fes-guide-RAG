from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.schemas.place import PlaceOut


class FavoriteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    saved_at: datetime
    place: PlaceOut


class FavoriteToggleResponse(BaseModel):
    place_id: int
    is_favorite: bool
