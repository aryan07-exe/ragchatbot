from sqlalchemy import Column, String
from sqlalchemy.dialects.postgresql import UUID
import uuid
from db import Base

class User(Base):
    __tablename__ = "user_details"

    user_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
