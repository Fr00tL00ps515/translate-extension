from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, status
from fastapi import Path as PathParam
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

DB_PATH = Path(__file__).parent / "app.db"
PAGE_SIZE = 50


app = FastAPI(title="Translate Extension API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

engine = create_engine(f"sqlite:///{DB_PATH}", echo=False)


class Base(DeclarativeBase):
    pass


class Word(Base):
    __tablename__ = "words"

    id: Mapped[int] = mapped_column(primary_key=True)
    english: Mapped[str] = mapped_column(unique=True)
    russian: Mapped[str] = mapped_column(unique=False)


Base.metadata.create_all(engine)


class WordOut(BaseModel):
    word_index: int
    english: str
    russian: str


class PagesOut(BaseModel):
    number_of_pages: int


def to_out(rows) -> list[WordOut]:
    return [WordOut(word_index=r.id, english=r.english, russian=r.russian) for r in rows]


@app.post("/", status_code=status.HTTP_201_CREATED, response_model=WordOut)
def post_word(english: Annotated[str, Query(min_length=1)], russian: Annotated[str, Query(min_length=1)]):
    english, russian = english.strip(), russian.strip()
    if not english or not russian:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Words must not be blank")
    with Session(engine) as session:
        word = Word(english=english, russian=russian)
        session.add(word)
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Word already exists")
        return WordOut(word_index=word.id, english=word.english, russian=word.russian)


@app.get("/all", response_model=list[WordOut])
def get_all_words():
    with Session(engine) as session:
        return to_out(session.scalars(select(Word).order_by(Word.id)).all())


@app.get("/number-of-pages", response_model=PagesOut)
def get_number_of_pages():
    with Session(engine) as session:
        count = session.scalar(select(func.count()).select_from(Word)) or 0
    return PagesOut(number_of_pages=(count + PAGE_SIZE - 1) // PAGE_SIZE)


@app.get("/page/{page_index}", response_model=list[WordOut])
def get_page(page_index: Annotated[int, PathParam(ge=0)]):
    with Session(engine) as session:
        stmt = select(Word).order_by(Word.id).offset(page_index * PAGE_SIZE).limit(PAGE_SIZE)
        words = session.scalars(stmt).all()
    if not words:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Page not found")
    return to_out(words)
