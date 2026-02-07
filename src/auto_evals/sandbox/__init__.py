"""Sandbox module for isolated code execution.

Supports two execution backends:
1. Local sandbox (executor.py) - In-process Python execution with restricted imports
2. AWS Code Interpreter (aws_code_interpreter.py) - AWS Bedrock AgentCore sandbox

Set USE_AWS_SANDBOX=true environment variable to use AWS backend.
"""

from auto_evals.sandbox.executor import (
    CodeExecutor,
    ExecutionResult,
    create_sandbox_tools,
)
from auto_evals.sandbox.interpreter import (
    PythonInterpreter,
    run_python_code,
)
from auto_evals.sandbox.aws_code_interpreter import (
    aws_execute_python,
    aws_execute_command,
    aws_write_files,
    aws_clone_repository,
    create_aws_sandbox_tools,
    reset_session,
    transfer_local_files_to_sandbox,
)

__all__ = [
    # Local sandbox
    "CodeExecutor",
    "create_sandbox_tools",
    "ExecutionResult",
    "PythonInterpreter",
    "run_python_code",
    # AWS sandbox
    "aws_execute_python",
    "aws_execute_command",
    "aws_write_files",
    "aws_clone_repository",
    "create_aws_sandbox_tools",
    "reset_session",
    "transfer_local_files_to_sandbox",
]
