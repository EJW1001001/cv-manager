"""Request/response models for the editable candidate profile."""

from typing import Any

from pydantic import BaseModel, Field, model_validator


class ProfileField(BaseModel):
    """One titled value; ``id`` is stable, ``label`` is the editable title."""

    id: str = Field(min_length=1)
    label: str
    value: Any


class ProfileSection(BaseModel):
    """A titled group of fields, in display order."""

    id: str = Field(min_length=1)
    title: str
    fields: list[ProfileField]

    @model_validator(mode="after")
    def unique_field_ids(self):
        ids = [field.id for field in self.fields]
        if len(ids) != len(set(ids)):
            raise ValueError(f"Duplicate field id in section {self.id}")
        return self


class ProfileDocument(BaseModel):
    """The whole profile. At least one section, so a bad request cannot wipe it."""

    sections: list[ProfileSection] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_section_ids(self):
        ids = [section.id for section in self.sections]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate section id")
        return self
