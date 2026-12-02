"""Fixture specifications for the analyzer tests."""

import json


def _json(doc: dict) -> bytes:
    return json.dumps(doc).encode()


def _ok(schema: dict | None = None, *codes: str) -> dict:
    responses = {"200": {"description": "ok", **({"content": {"application/json": {"schema": schema}}} if schema else {})}}
    responses.update({c: {"description": c} for c in codes})
    return responses


BEARER = {"bearerAuth": {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}}

# Deliberately weak API: every check should have something to say.
VULNERABLE = {
    "openapi": "3.0.3",
    "info": {"title": "Weak API", "version": "1"},
    "servers": [{"url": "http://api.example.com/v1"}, {"url": "http://localhost:8000"}],
    "components": {
        "securitySchemes": BEARER,
        "schemas": {
            "User": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "email": {"type": "string", "maxLength": 100},
                    "password_hash": {"type": "string"},
                    "ssn": {"type": "string"},
                    "classname": {"type": "string"},  # must NOT match "ssn" inside a word
                    "manager": {"$ref": "#/components/schemas/User"},  # cycle must not hang the walker
                },
            },
            "Order": {
                "type": "object",
                "properties": {"note": {"type": "string"}, "items": {"type": "array", "items": {"type": "string"}}},
            },
        },
    },
    "security": [{"bearerAuth": []}],
    "paths": {
        "/users/{userId}": {
            "get": {"responses": _ok({"$ref": "#/components/schemas/User"})},
        },
        "/orders": {
            "post": {
                "requestBody": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Order"}}}},
                "responses": _ok(None, "401"),
            }
        },
        "/login": {
            "post": {
                "security": [],
                "responses": _ok({"type": "object", "properties": {"access_token": {"type": "string"}}}),
            }
        },
        "/admin/purge": {"delete": {"security": [], "responses": _ok()}},
        "/products": {"get": {"security": [], "responses": _ok()}},
        "/health": {"get": {"security": [], "responses": _ok()}},
    },
}

# Well-built API: nothing to report.
CLEAN = {
    "openapi": "3.0.3",
    "info": {"title": "Good API", "version": "1"},
    "servers": [{"url": "https://api.example.com"}],
    "components": {"securitySchemes": BEARER},
    "security": [{"bearerAuth": []}],
    "paths": {
        "/orders": {
            "post": {
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "properties": {
                                    "note": {"type": "string", "maxLength": 200},
                                    "tags": {"type": "array", "maxItems": 10, "items": {"type": "string", "maxLength": 20}},
                                },
                            }
                        }
                    }
                },
                "responses": _ok(None, "401", "429"),
            }
        }
    },
}

NO_SECURITY_AT_ALL = {
    "openapi": "3.0.0",
    "info": {"title": "Open", "version": "1"},
    "paths": {"/a": {"get": {"responses": _ok()}}, "/b": {"post": {"responses": _ok()}}},
}

SWAGGER2 = {
    "swagger": "2.0",
    "info": {"title": "Old", "version": "1"},
    "host": "old.example.com",
    "schemes": ["http", "https"],
    "securityDefinitions": {"key": {"type": "apiKey", "in": "header", "name": "X-Key"}},
    "security": [{"key": []}],
    "paths": {
        "/pets/{petId}": {
            "get": {
                "parameters": [{"name": "petId", "in": "path", "required": True, "type": "string"}],
                "responses": {"200": {"description": "ok", "schema": {"type": "object", "properties": {"secret": {"type": "string"}}}}},
            },
            "post": {
                "parameters": [{"in": "body", "name": "b", "schema": {"type": "object", "properties": {"bio": {"type": "string"}}}}],
                "responses": {"default": {"description": "any"}},
            },
        }
    },
}


def raw(doc: dict) -> bytes:
    return _json(doc)
