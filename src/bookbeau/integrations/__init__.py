class PermanentError(Exception):
    """A foreign-service call that can never succeed (e.g. an invalid phone number).

    The outbox worker gives up at once instead of retrying. Any other exception
    is treated as transient and retried with backoff.
    """
