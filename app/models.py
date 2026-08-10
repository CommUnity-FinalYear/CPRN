from sqlalchemy.orm import Mapped, mapped_column
from .database import Base

class Item(Base):
    __tablename__ = "items"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    title: Mapped[str] = mapped_column(index=True)
    description: Mapped[str | None] = mapped_column(index=True)
    is_active: Mapped[bool] = mapped_column(default=True)
