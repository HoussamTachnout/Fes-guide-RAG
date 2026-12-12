from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models import Favorite, Place, User
from app.schemas.favorite import FavoriteOut, FavoriteToggleResponse

router = APIRouter(prefix="/api/favorites", tags=["Favoris"])


@router.get("", response_model=List[FavoriteOut])
def list_favorites(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return (
        db.query(Favorite)
        .options(joinedload(Favorite.place))
        .filter(Favorite.user_id == current_user.id)
        .order_by(Favorite.saved_at.desc(), Favorite.id.desc())
        .all()
    )


@router.post("/{place_id}", response_model=FavoriteToggleResponse)
def toggle_favorite(
    place_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Bascule le statut favori : ajoute si absent, retire si déjà présent."""
    if db.get(Place, place_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lieu introuvable.")

    existing = (
        db.query(Favorite)
        .filter(Favorite.user_id == current_user.id, Favorite.place_id == place_id)
        .first()
    )
    if existing:
        db.delete(existing)
        db.commit()
        return FavoriteToggleResponse(place_id=place_id, is_favorite=False)

    db.add(Favorite(user_id=current_user.id, place_id=place_id))
    try:
        db.commit()
    except IntegrityError:  # double requête simultanée : le favori existe déjà
        db.rollback()
    return FavoriteToggleResponse(place_id=place_id, is_favorite=True)
