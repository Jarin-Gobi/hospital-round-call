from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base

def utcnow():
    return datetime.now(timezone.utc)

class Room(Base):
    __tablename__ = 'rooms'
    room_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    room_number: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    assignments: Mapped[list['BedAssignment']] = relationship(back_populates='room')

class Patient(Base):
    __tablename__ = 'patients'
    patient_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    test_patient_name: Mapped[str] = mapped_column(String(60), nullable=False)
    phone_number: Mapped[str | None] = mapped_column(String(25), nullable=True)
    notification_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    assignment: Mapped['BedAssignment | None'] = relationship(back_populates='patient', uselist=False)

class BedAssignment(Base):
    __tablename__ = 'bed_assignments'
    assignment_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey('rooms.room_id'), nullable=False)
    bed_number: Mapped[int] = mapped_column(Integer, nullable=False)
    patient_id: Mapped[str] = mapped_column(ForeignKey('patients.patient_id'), unique=True, nullable=False)
    room: Mapped[Room] = relationship(back_populates='assignments')
    patient: Mapped[Patient] = relationship(back_populates='assignment')
    __table_args__ = (UniqueConstraint('room_id', 'bed_number', name='uq_bed_per_room'),)

class Device(Base):
    __tablename__ = 'devices'
    device_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    device_name: Mapped[str] = mapped_column(String(80), nullable=False)
    device_status: Mapped[str] = mapped_column(String(30), nullable=False, default='not_connected')
    last_connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class Notification(Base):
    __tablename__ = 'notifications'
    event_id: Mapped[str] = mapped_column(String(70), primary_key=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey('patients.patient_id'), nullable=False)
    room_number_snapshot: Mapped[str] = mapped_column(String(10), nullable=False)
    bed_number_snapshot: Mapped[int] = mapped_column(Integer, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    sms_status: Mapped[str] = mapped_column(String(25), default='not_requested', nullable=False)
    esp32_status: Mapped[str] = mapped_column(String(25), default='pending', nullable=False)
    arduino_status: Mapped[str] = mapped_column(String(25), default='pending', nullable=False)

class NotificationDelivery(Base):
    __tablename__ = 'notification_deliveries'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[str] = mapped_column(ForeignKey('notifications.event_id'), nullable=False)
    device_id: Mapped[str] = mapped_column(ForeignKey('devices.device_id'), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default='pending')
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    arduino_ack_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint('event_id', 'device_id', name='uq_delivery_event_device'),)

class SmsDelivery(Base):
    __tablename__ = 'sms_deliveries'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[str] = mapped_column(ForeignKey('notifications.event_id'), unique=True, nullable=False)
    provider_message_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default='not_requested', nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
