"""Stored community objects: authors (lightweight identities) and comments."""

from __future__ import annotations

from pydantic import BaseModel, Field


class Author(BaseModel):
    """A lightweight identity: a display name bound to a secret token kept on the person's device.

    Stands in for real accounts (Cognito, Phase E). Only a SHA-256 hash of the token is stored.
    """

    author_id: str
    token_hash: str
    display_name: str = Field(min_length=1, max_length=40)
    created_at: str


class Comment(BaseModel):
    comment_id: str
    recipe_id: str
    author_id: str
    author_name: str
    text: str = Field(min_length=1, max_length=1000)
    created_at: str
    hidden: bool = False
    reporters: list[str] = Field(default_factory=list)
