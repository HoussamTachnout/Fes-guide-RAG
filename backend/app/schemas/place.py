from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict

Category = Literal["monument", "artisanat", "gastronomie", "pratique"]


class PlaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    quartier: str
    category: Category
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    opening_hours: Optional[str] = None
    entry_fee: Optional[str] = None
    short_description: str
