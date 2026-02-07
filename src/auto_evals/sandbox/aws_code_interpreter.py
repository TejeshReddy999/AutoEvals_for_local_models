"""AWS Bedrock AgentCore Code Interpreter integration.

This module provides code execution in AWS Bedrock's isolated sandbox environment.
Based on: https://github.com/madhurprash/code_execution_with_mcp
"""

import json
import logging
import os
from typing import (
    Any,
    Dict,
    Optional,
)

import boto3
from botocore.exceptions import ClientError
from langchain_core.tools import tool


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)


# Global session state
_dp_client = None
_cp_client = None
_interpreter_id: Optional[str] = None
_session_id: Optional[str] = None
_env_initialized: bool = False


DEFAULT_INTERPRETER_NAME: str = "auto-evals-interpreter"
DEFAULT_SESSION_TIMEOUT: int = 4 * 60 * 60  # 4 hours


def _get_or_create_code_client(
    region: Optional[str] = None,
    timeout_seconds: int = DEFAULT_SESSION_TIMEOUT,
) -> None:
    """Initialize boto3 clients and ensure an ACTIVE Code Interpreter session exists.

    Args:
        region: AWS region for the Code Interpreter
        timeout_seconds: Session timeout in seconds
    """
    global _dp_client, _cp_client, _interpreter_id, _session_id, _env_initialized

    region = region or os.getenv("AWS_REGION", "us-east-1")
    interpreter_name = os.getenv("CODE_INTERPRETER_NAME", DEFAULT_INTERPRETER_NAME)
    interpreter_id_env = os.getenv("CODE_INTERPRETER_ID")
    role_arn = os.getenv("CODE_INTERPRETER_ROLE_ARN")

    # Create boto3 clients once
    if _dp_client is None or _cp_client is None:
        logger.info("Creating boto3 clients for Code Interpreter")
        _dp_client = boto3.client("bedrock-agentcore", region_name=region)
        _cp_client = boto3.client("bedrock-agentcore-control", region_name=region)
        logger.info("Boto3 clients created successfully")

    # Get or create Code Interpreter
    if _interpreter_id is None:
        if interpreter_id_env:
            logger.info(f"Using Code Interpreter from environment: {interpreter_id_env}")
            _interpreter_id = interpreter_id_env
        else:
            logger.info("Creating Code Interpreter")
            if not role_arn:
                raise ValueError(
                    "CODE_INTERPRETER_ROLE_ARN must be set to create a new Code Interpreter"
                )

            try:
                response = _cp_client.create_code_interpreter(
                    name=interpreter_name,
                    description="Auto-Evals code execution sandbox",
                    executionRoleArn=role_arn,
                    networkConfiguration={"networkMode": "PUBLIC"},
                )
                _interpreter_id = response["codeInterpreterId"]
                logger.info(f"Created new Code Interpreter: {_interpreter_id}")
            except ClientError as e:
                if e.response['Error']['Code'] == 'ConflictException':
                    logger.info("Interpreter exists, finding it by name...")
                    list_response = _cp_client.list_code_interpreters(maxResults=100)
                    for interpreter in list_response.get("codeInterpreters", []):
                        if interpreter.get("name") == interpreter_name:
                            _interpreter_id = interpreter["codeInterpreterId"]
                            logger.info(f"Found Code Interpreter: {_interpreter_id}")
                            break
                    if _interpreter_id is None:
                        raise ValueError(
                            f"Interpreter '{interpreter_name}' exists but couldn't be found. "
                            f"Set CODE_INTERPRETER_ID environment variable."
                        )
                else:
                    raise

    # Get or create session
    if _session_id is None:
        logger.info("Checking for existing active sessions...")
        try:
            sessions_response = _dp_client.list_code_interpreter_sessions(
                codeInterpreterIdentifier=_interpreter_id,
                status="READY",
                maxResults=10
            )
            sessions = sessions_response.get("items", [])

            if sessions:
                _session_id = sessions[0].get("sessionId")
                logger.info(f"Reusing existing READY session: {_session_id}")
                return
        except Exception as e:
            logger.warning(f"Failed to list sessions: {e}")

        # Start new session
        session_response = _dp_client.start_code_interpreter_session(
            codeInterpreterIdentifier=_interpreter_id,
            name="auto-evals-session",
            sessionTimeoutSeconds=timeout_seconds,
        )
        _session_id = session_response["sessionId"]
        _env_initialized = False
        logger.info(f"Started new session: {_session_id}")


def _call_tool(
    tool_name: str,
    arguments: Dict[str, Any],
) -> Dict[str, Any]:
    """Call a tool on the Code Interpreter.

    Args:
        tool_name: Name of the tool (executeCode, executeCommand, writeFiles)
        arguments: Arguments for the tool

    Returns:
        Dictionary with the tool result
    """
    global _dp_client, _interpreter_id, _session_id

    if not _dp_client or not _interpreter_id or not _session_id:
        raise RuntimeError("Code Interpreter not initialized")

    logger.debug(f"Calling tool: {tool_name}")

    try:
        response = _dp_client.invoke_code_interpreter(
            codeInterpreterIdentifier=_interpreter_id,
            sessionId=_session_id,
            name=tool_name,
            arguments=arguments,
        )

        for event in response["stream"]:
            if "result" in event:
                result = event["result"]
                logger.debug(f"Tool result: {json.dumps(result, indent=2, default=str)}")
                return result

        return {"isError": True, "content": [{"text": "No result in response stream"}]}

    except Exception as e:
        logger.error(f"Error calling tool {tool_name}: {e}")
        return {"isError": True, "content": [{"text": f"Tool execution error: {str(e)}"}]}


@tool
def aws_execute_python(
    code: str,
    description: str = "",
) -> str:
    """Execute Python code in AWS Bedrock AgentCore Code Interpreter sandbox.

    This tool executes Python code in an isolated AWS sandbox environment with:
    - Python 3.12 runtime
    - Common libraries (requests, pandas, numpy, etc.)
    - Persistent session state across calls
    - Network access for API calls

    Args:
        code: Python code to execute
        description: Optional description of what the code does

    Returns:
        JSON string with execution results including stdout, stderr, and exitCode

    Example:
        >>> aws_execute_python("print('Hello, world!')", "Test greeting")
        '{"structuredContent": {"stdout": "Hello, world!\\n", "stderr": "", "exitCode": 0}}'
    """
    global _env_initialized

    if description:
        logger.info(f"Executing code: {description}")
    else:
        logger.info("Executing Python code in AWS sandbox")

    try:
        region = os.getenv("AWS_REGION", "us-east-1")
        _get_or_create_code_client(region)

        # Initialize environment variables once per session
        if not _env_initialized:
            logger.info("Initializing environment variables in code interpreter session")
            env_vars = {
                "GITHUB_TOKEN": os.getenv("GITHUB_TOKEN", ""),
                "ANTHROPIC_API_KEY": os.getenv("ANTHROPIC_API_KEY", ""),
            }
            env_setup = "import os\n"
            for key, value in env_vars.items():
                if value:
                    escaped_value = value.replace("'", "\\'")
                    env_setup += f"os.environ['{key}'] = '{escaped_value}'\n"

            code = env_setup + "\n" + code
            _env_initialized = True

        # Add description as comment
        if description:
            code = f"# {description}\n{code}"

        # Execute code
        result = _call_tool(
            "executeCode",
            {
                "code": code,
                "language": "python",
                "clearContext": False,
            },
        )

        if result and not result.get("isError"):
            logger.info("Code execution completed successfully")
            return json.dumps(result, indent=2)

        logger.error(f"Code execution failed: {result}")
        return json.dumps({
            "isError": True,
            "content": result.get("content", [{"text": "No result returned"}]),
        })

    except Exception as e:
        logger.error(f"Code execution failed: {e}")
        return json.dumps({
            "isError": True,
            "content": [{"text": f"Execution error: {str(e)}"}],
        })


@tool
def aws_execute_command(
    command: str,
) -> str:
    """Execute a shell command in the AWS sandbox.

    Args:
        command: Shell command to execute

    Returns:
        JSON string with command output
    """
    logger.info(f"Executing command: {command[:50]}...")

    try:
        _get_or_create_code_client()

        result = _call_tool("executeCommand", {"command": command})

        if result and not result.get("isError"):
            return json.dumps(result, indent=2)

        return json.dumps({
            "isError": True,
            "content": result.get("content", [{"text": "Command failed"}]),
        })

    except Exception as e:
        logger.error(f"Command execution failed: {e}")
        return json.dumps({
            "isError": True,
            "content": [{"text": f"Execution error: {str(e)}"}],
        })


@tool
def aws_write_files(
    files: list[dict],
) -> str:
    """Write files to the AWS sandbox filesystem.

    Args:
        files: List of dicts with 'path' and 'text' keys

    Returns:
        JSON string with write result
    """
    logger.info(f"Writing {len(files)} files to sandbox")

    try:
        _get_or_create_code_client()

        result = _call_tool("writeFiles", {"content": files})

        if result and not result.get("isError"):
            logger.info(f"Successfully wrote {len(files)} files")
            return json.dumps(result, indent=2)

        return json.dumps({
            "isError": True,
            "content": result.get("content", [{"text": "Write failed"}]),
        })

    except Exception as e:
        logger.error(f"File write failed: {e}")
        return json.dumps({
            "isError": True,
            "content": [{"text": f"Write error: {str(e)}"}],
        })


def reset_session() -> None:
    """Reset the Code Interpreter session."""
    global _session_id, _env_initialized

    if _dp_client and _interpreter_id and _session_id:
        try:
            _dp_client.stop_code_interpreter_session(
                codeInterpreterIdentifier=_interpreter_id,
                sessionId=_session_id,
            )
            logger.info(f"Stopped session: {_session_id}")
        except Exception as e:
            logger.warning(f"Error stopping session: {e}")

    _session_id = None
    _env_initialized = False


@tool
def aws_clone_repository(
    repo_url: str,
    target_dir: str = "/workspace/repo",
) -> str:
    """Clone a GitHub repository directly into the AWS sandbox.

    This clones the repository INSIDE the AWS sandbox environment,
    making files available for code execution without needing file transfers.

    Args:
        repo_url: GitHub repository URL (https://github.com/owner/repo)
        target_dir: Target directory in sandbox (default: /workspace/repo)

    Returns:
        JSON string with clone result including the path to the cloned repo
    """
    logger.info(f"Cloning repository to AWS sandbox: {repo_url}")

    try:
        _get_or_create_code_client()

        # Clone using git command in the sandbox
        clone_command = f"git clone --depth 1 {repo_url} {target_dir}"
        result = _call_tool("executeCommand", {"command": clone_command})

        if result and not result.get("isError"):
            logger.info(f"Successfully cloned repository to {target_dir}")
            return json.dumps({
                "success": True,
                "repo_url": repo_url,
                "sandbox_path": target_dir,
                "message": f"Repository cloned to {target_dir} in AWS sandbox",
            })

        logger.error(f"Clone failed: {result}")
        return json.dumps({
            "isError": True,
            "content": result.get("content", [{"text": "Clone failed"}]),
        })

    except Exception as e:
        logger.error(f"Repository clone failed: {e}")
        return json.dumps({
            "isError": True,
            "content": [{"text": f"Clone error: {str(e)}"}],
        })


def transfer_local_files_to_sandbox(
    local_path: str,
    sandbox_path: str = "workspace",
    file_extensions: Optional[list[str]] = None,
    max_file_size: int = 1_000_000,
) -> str:
    """Transfer local files to the AWS sandbox.

    Reads files from a local directory and writes them to the AWS sandbox
    using the writeFiles tool. This bridges the gap between local file operations
    and AWS sandbox code execution.

    Args:
        local_path: Path to local directory or file
        sandbox_path: Target path in sandbox (relative path)
        file_extensions: Optional list of extensions to include (e.g., ['.py', '.json'])
        max_file_size: Maximum file size in bytes to transfer (default: 1MB)

    Returns:
        JSON string with transfer result
    """
    from pathlib import Path

    logger.info(f"Transferring files from {local_path} to sandbox:{sandbox_path}")

    local_path_obj = Path(local_path)
    if not local_path_obj.exists():
        return json.dumps({
            "isError": True,
            "content": [{"text": f"Local path does not exist: {local_path}"}],
        })

    files_to_transfer: list[dict] = []

    # Default extensions for code files
    if file_extensions is None:
        file_extensions = [
            ".py", ".js", ".ts", ".jsx", ".tsx",
            ".json", ".yaml", ".yml", ".toml",
            ".md", ".txt", ".sh",
        ]

    if local_path_obj.is_file():
        # Single file transfer
        try:
            content = local_path_obj.read_text(encoding="utf-8")
            if len(content) <= max_file_size:
                files_to_transfer.append({
                    "path": f"{sandbox_path}/{local_path_obj.name}",
                    "text": content,
                })
        except Exception as e:
            logger.warning(f"Could not read file {local_path}: {e}")
    else:
        # Directory transfer
        for file_path in local_path_obj.rglob("*"):
            if not file_path.is_file():
                continue

            # Skip hidden files and directories
            if any(part.startswith(".") for part in file_path.parts):
                continue

            # Check extension filter
            if file_extensions and file_path.suffix not in file_extensions:
                continue

            try:
                content = file_path.read_text(encoding="utf-8")
                if len(content) > max_file_size:
                    logger.warning(f"Skipping large file: {file_path}")
                    continue

                # Calculate relative path within the local directory
                relative_path = file_path.relative_to(local_path_obj)
                sandbox_file_path = f"{sandbox_path}/{relative_path}"

                files_to_transfer.append({
                    "path": sandbox_file_path,
                    "text": content,
                })
            except Exception as e:
                logger.warning(f"Could not read file {file_path}: {e}")

    if not files_to_transfer:
        return json.dumps({
            "isError": True,
            "content": [{"text": f"No files found to transfer from {local_path}"}],
        })

    logger.info(f"Transferring {len(files_to_transfer)} files to sandbox")

    try:
        _get_or_create_code_client()
        result = _call_tool("writeFiles", {"content": files_to_transfer})

        if result and not result.get("isError"):
            logger.info(f"Successfully transferred {len(files_to_transfer)} files")
            return json.dumps({
                "success": True,
                "files_transferred": len(files_to_transfer),
                "sandbox_path": sandbox_path,
                "file_paths": [f["path"] for f in files_to_transfer],
            })

        return json.dumps({
            "isError": True,
            "content": result.get("content", [{"text": "Transfer failed"}]),
        })

    except Exception as e:
        logger.error(f"File transfer failed: {e}")
        return json.dumps({
            "isError": True,
            "content": [{"text": f"Transfer error: {str(e)}"}],
        })


def create_aws_sandbox_tools() -> list:
    """Create AWS sandbox tools for agent use.

    Returns:
        List of tool functions
    """
    return [
        aws_execute_python,
        aws_execute_command,
        aws_write_files,
        aws_clone_repository,
    ]
