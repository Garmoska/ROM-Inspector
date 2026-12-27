"""Exceptions for the independent Game IR runtime."""

class GameIrError(Exception):
    pass

class GameIrValidationError(GameIrError):
    pass

class GameIrResourceError(GameIrError):
    pass

class GameIrRuntimeError(GameIrError):
    pass
