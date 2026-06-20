from pydantic import BaseModel


class NewsItem(BaseModel):
    id: str
    title: str
    one_liner: str
    severity: int
    buzz: int
    threat_type: str
    affected: str
    source_url: str = ""
    source_name: str = ""
    article_text: str = ""


class NewsList(BaseModel):
    date: str
    items: list[NewsItem]


class Concept(BaseModel):
    term: str
    category: str
    short_definition: str
    technical_explanation: str


class Analysis(BaseModel):
    summary: str
    technical_explanation: str
    concepts: list[Concept]
    key_terms: list[str] = []
