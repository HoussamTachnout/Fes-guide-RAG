from __future__ import annotations

from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.favorite import Favorite


class Place(Base):
    __tablename__ = "places"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(150), unique=True, index=True, nullable=False)
    # Ex. : Talaa Kebira, R'cif, Batha, Mellah, Ville Nouvelle...
    quartier: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    # monument | artisanat | gastronomie | pratique
    category: Mapped[str] = mapped_column(String(30), index=True, nullable=False)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    opening_hours: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    entry_fee: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    short_description: Mapped[str] = mapped_column(Text, nullable=False)

    favorites: Mapped[List["Favorite"]] = relationship(
        back_populates="place", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Place id={self.id} name={self.name!r}>"
