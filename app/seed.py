from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import Room, Patient, BedAssignment, Device

def seed_demo_data(db: Session):
    """Insert only missing demo records. Do not overwrite later patient transfers."""
    for room_no in range(301, 306):
        room_number = str(room_no)
        room = db.scalar(select(Room).where(Room.room_number == room_number))
        if room is None:
            room = Room(room_number=room_number, capacity=6)
            db.add(room)
            db.flush()
        for bed in range(1, 7):
            patient_id = f'P{room_number}{bed:03d}'
            patient = db.get(Patient, patient_id)
            if patient is None:
                patient = Patient(patient_id=patient_id, test_patient_name=f'가상환자-{patient_id}')
                db.add(patient)
                db.flush()
            existing = db.scalar(select(BedAssignment).where(BedAssignment.patient_id == patient_id))
            occupied = db.scalar(select(BedAssignment).where(BedAssignment.room_id == room.room_id, BedAssignment.bed_number == bed))
            if existing is None and occupied is None:
                db.add(BedAssignment(room_id=room.room_id, bed_number=bed, patient_id=patient_id))
    if db.get(Device, 'ESP32-001') is None:
        db.add(Device(device_id='ESP32-001', device_name='통합 테스트 ESP32'))
    db.commit()
