from pydantic import ValidationError as ContractError
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

def exception_handler(exc, context):
    if isinstance(exc, ContractError):
        return Response({'detail': [{'loc': list(error['loc']), 'msg': error['msg']} for error in exc.errors()]}, status=400)
    if isinstance(exc, ValueError):
        return Response({'detail': str(exc)}, status=400)
    response = drf_exception_handler(exc, context)
    if response is not None:
        return response
    return None
