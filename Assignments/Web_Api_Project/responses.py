# responses.py - A03
# every response from the api goes through api_response() so they all have the same shape.
# this file doesnt know anything about mongo, it just gets plain python data (dicts/lists)
# so it would work the same if the database was postgres.

from fastapi.responses import JSONResponse


def api_response(data=None, *, response_code=200, error_response=None,
                 total_size=None, offset=None, limit=None):
    """Build the standard response dict.

    data can be a list (a collection), a dict (one thing) or None (an error).
    size is worked out here from data so it always matches what was actually sent.
    total_size has to come from the endpoint since only it knows the count before paging.
    """
    if isinstance(data, list):
        size = len(data)
    elif data is None:
        size = 0
    else:
        size = 1
        if total_size is None:
            total_size = 1          # one thing found = 1 total

    return {
        "response_code": response_code,
        "error_response": error_response,
        "data": data,
        "total_size": total_size,
        "size": size,
        "offset": offset,
        "limit": limit,
    }


def error_json(status_code, message, details=None, headers=None):
    """An error in the same standard shape, with the real HTTP status code.
    the exception handlers in api.py call this."""
    error = {"message": message}
    if details:
        error["details"] = details
    return JSONResponse(
        status_code=status_code,
        content=api_response(None, response_code=status_code, error_response=error),
        headers=headers,
    )
