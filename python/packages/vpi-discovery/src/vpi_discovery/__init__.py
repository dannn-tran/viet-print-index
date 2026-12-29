"""Web-page PDF and Veridian catalogue asset discovery."""

from vpi_discovery.http import HttpClient
from vpi_discovery.models import (
    InvalidVeridianIssueDate,
    InvalidVeridianPageCollectionEntry,
    MissingVeridianDocumentOid,
    MissingVeridianPageCollectionMetadata,
    VeridianDiscoveryError,
    VeridianDocumentOidMismatch,
    VeridianIssue,
    VeridianIssuePageError,
    VeridianPage,
)
from vpi_discovery.veridian import VeridianDiscovery
from vpi_discovery.veridian_client import HttpVeridianClient, VeridianClient
from vpi_discovery.web_page import enumerate_web_page_pdfs

__all__ = [
    "VeridianIssue",
    "VeridianPage",
    "VeridianDiscovery",
    "InvalidVeridianIssueDate",
    "InvalidVeridianPageCollectionEntry",
    "MissingVeridianDocumentOid",
    "VeridianDocumentOidMismatch",
    "MissingVeridianPageCollectionMetadata",
    "VeridianDiscoveryError",
    "VeridianIssuePageError",
    "HttpClient",
    "HttpVeridianClient",
    "VeridianClient",
    "enumerate_web_page_pdfs",
]
