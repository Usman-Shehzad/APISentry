import json

OPENAPI3 = {
    "openapi": "3.0.3",
    "info": {"title": "Shop API", "version": "1.2.0"},
    "servers": [{"url": "https://api.shop.io/v1"}],
    "security": [{"bearerAuth": []}],
    "components": {
        "securitySchemes": {"bearerAuth": {"type": "http", "scheme": "bearer"}},
    },
    "paths": {
        "/users/{id}/orders": {
            "get": {"summary": "List orders"},
            "post": {},
            "parameters": [{"name": "id", "in": "path"}],
        },
        "/health": {"get": {"security": []}},  # explicit override: public
        "/maybe": {"get": {"security": [{}, {"bearerAuth": []}]}},  # optional auth
    },
}

SWAGGER2_YAML = b"""
swagger: "2.0"
info: {title: Legacy, version: "0.1"}
host: legacy.example.com
basePath: /api
schemes: [https]
securityDefinitions:
  key: {type: apiKey, in: header, name: X-Key}
paths:
  /items:
    get: {security: [{key: []}]}
    delete: {}
"""


def as_bytes(doc: dict) -> bytes:
    return json.dumps(doc).encode()
