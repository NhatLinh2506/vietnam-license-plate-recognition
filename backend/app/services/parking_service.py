from fastapi import HTTPException
from sqlalchemy import func, select

from backend.app.models.tables import ParkingSession, Vehicle


def open_parking_session(db, plate):
    vehicle = db.scalar(select(Vehicle).where(Vehicle.plate_number == plate))
    session = ParkingSession(
        plate_number=plate,
        active_plate=plate,
        vehicle_id=vehicle.id if vehicle else None,
        was_registered=vehicle is not None,
    )
    db.add(session)
    return session


def close_parking_session(db, plate):
    session = db.scalar(
        select(ParkingSession).where(ParkingSession.active_plate == plate).with_for_update()
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy xe đang trong bãi")

    session.active_plate = None
    session.check_out_at = func.now()
    return session


def serialize_session(session):
    return {
        "id": session.id,
        "plate_number": session.plate_number,
        "vehicle_id": session.vehicle_id,
        "registered": session.was_registered,
        "status": "IN" if session.active_plate is not None else "OUT",
        "check_in_at": session.check_in_at.isoformat() if session.check_in_at else None,
        "check_out_at": session.check_out_at.isoformat() if session.check_out_at else None,
    }
