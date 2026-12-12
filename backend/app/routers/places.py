from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Place
from app.schemas.place import Category, PlaceOut

router = APIRouter(prefix="/api/places", tags=["Lieux"])


@router.get("", response_model=List[PlaceOut])
def list_places(
    quartier: Optional[str] = Query(None, description="Filtre exact sur le quartier"),
    category: Optional[Category] = Query(None, description="monument | artisanat | gastronomie | pratique"),
    db: Session = Depends(get_db),
):
    query = db.query(Place)
    if quartier:
        query = query.filter(Place.quartier == quartier)
    if category:
        query = query.filter(Place.category == category)
    return query.order_by(Place.id).all()


@router.get("/{place_id}", response_model=PlaceOut)
def get_place(place_id: int, db: Session = Depends(get_db)):
    place = db.get(Place, place_id)
    if place is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lieu introuvable.")
    return place
