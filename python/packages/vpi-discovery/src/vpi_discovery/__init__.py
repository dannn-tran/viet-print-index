"""Web-page PDF and Veridian catalogue asset discovery."""

from vpi_discovery.http import HttpClient
from vpi_discovery.models import VeridianIssue, VeridianPage, VeridianSource
from vpi_discovery.veridian import enumerate_veridian_issues
from vpi_discovery.veridian_client import HttpVeridianClient, VeridianClient
from vpi_discovery.web_page import enumerate_web_page_pdfs

__all__ = [
    "VeridianIssue",
    "VeridianPage",
    "VeridianSource",
    "HttpClient",
    "HttpVeridianClient",
    "VeridianClient",
    "enumerate_veridian_issues",
    "enumerate_web_page_pdfs",
]
