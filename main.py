
import re
import subprocess

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="AMS Nexus Linux Installer")


class InstallationRequest(BaseModel):
    application: str


def validate_package_name(application):
    package = application.strip().lower()

    # Validate Ubuntu package name format.
    # Prevent arbitrary shell commands and command injection.
    if not re.fullmatch(r"[a-z0-9][a-z0-9+.-]*", package):
        raise HTTPException(
            status_code=400,
            detail="Invalid application/package name"
        )

    return package


def execute_command(command, timeout=300):
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=timeout
    )

    if result.returncode != 0:
        error = result.stderr or result.stdout
        raise RuntimeError(error[-4000:])

    return result.stdout


def is_package_installed(package):
    result = subprocess.run(
        [
            "dpkg-query",
            "-W",
            "-f=${Status}",
            package
        ],
        capture_output=True,
        text=True
    )

    return (
        result.returncode == 0
        and "install ok installed" in result.stdout
    )


@app.get("/")
def health():
    return {
        "service": "AMS Nexus Linux Installer",
        "status": "running",
        "os": "Ubuntu 24.04"
    }


@app.get("/applications")
def list_applications():
    try:
        result = subprocess.run(
            ["dpkg-query", "-W", "-f=${binary:Package}\n"],
            capture_output=True,
            text=True,
            timeout=60
        )

        if result.returncode != 0:
            raise RuntimeError(result.stderr)

        applications = [
            package.strip()
            for package in result.stdout.splitlines()
            if package.strip()
        ]

        return {
            "status": "SUCCESS",
            "total_installed": len(applications),
            "applications": applications
        }

    except subprocess.TimeoutExpired:
        raise HTTPException(
            status_code=504,
            detail="Unable to retrieve installed applications"
        )

    except RuntimeError as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )


@app.post("/install")
def install_application(request: InstallationRequest):

    package = validate_package_name(request.application)

    try:
        # Check whether application is already installed
        if is_package_installed(package):
            return {
                "application": package,
                "action": "INSTALL",
                "status": "SUCCESS",
                "message": "Application is already installed"
            }

        # Update Ubuntu package repositories
        execute_command(
            ["apt-get", "update"],
            timeout=180
        )

        # Install requested application
        logs = execute_command(
            [
                "apt-get",
                "install",
                "-y",
                "--no-install-recommends",
                package
            ],
            timeout=300
        )

        # Verify installation
        if not is_package_installed(package):
            raise RuntimeError(
                "Installation completed but verification failed"
            )

        return {
            "application": package,
            "action": "INSTALL",
            "status": "SUCCESS",
            "message": f"{package} installed successfully",
            "logs": logs[-5000:]
        }

    except subprocess.TimeoutExpired:
        raise HTTPException(
            status_code=504,
            detail="Installation timed out"
        )

    except RuntimeError as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )


@app.post("/uninstall")
def uninstall_application(request: InstallationRequest):

    package = validate_package_name(request.application)

    try:
        # Check whether application is installed
        if not is_package_installed(package):
            return {
                "application": package,
                "action": "UNINSTALL",
                "status": "SUCCESS",
                "message": "Application is already uninstalled"
            }

        # Uninstall requested application
        logs = execute_command(
            [
                "apt-get",
                "remove",
                "-y",
                package
            ],
            timeout=300
        )

        # Verify uninstallation
        if is_package_installed(package):
            raise RuntimeError(
                "Uninstallation completed but verification failed"
            )

        return {
            "application": package,
            "action": "UNINSTALL",
            "status": "SUCCESS",
            "message": f"{package} uninstalled successfully",
            "logs": logs[-5000:]
        }

    except subprocess.TimeoutExpired:
        raise HTTPException(
            status_code=504,
            detail="Uninstallation timed out"
        )

    except RuntimeError as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )
