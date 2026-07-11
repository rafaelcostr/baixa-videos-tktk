class PipelineError(Exception):
    """Erro conhecido do pipeline."""

class CollectionCancelled(PipelineError):
    """Coleta interrompida pelo usuário."""

class StageError(PipelineError):
    def __init__(self, stage: str, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.stage = stage
        self.retryable = retryable
