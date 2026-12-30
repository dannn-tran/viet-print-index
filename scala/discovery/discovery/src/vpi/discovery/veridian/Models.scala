package vpi.discovery.veridian

import java.time.LocalDate

final case class VeridianPage(
    pageId: String,
    url: String,
    width: Int,
    height: Int,
)

final case class VeridianIssue(
    issueId: String,
    publishedOn: LocalDate,
    pages: Vector[VeridianPage],
)

sealed trait VeridianDiscoveryError

final case class VeridianRequestFailure(
    operation: String,
    statusCode: Int,
    responseBody: String,
) extends VeridianDiscoveryError

sealed trait VeridianIssuePageError extends VeridianDiscoveryError

final case class InvalidVeridianIssueDate(
    issueId: String,
    encodedDate: String,
) extends VeridianDiscoveryError

final case class MissingVeridianDocumentOid(issueId: String)
    extends VeridianIssuePageError

final case class VeridianDocumentOidMismatch(
    expectedIssueId: String,
    actualIssueId: String,
) extends VeridianIssuePageError

final case class MissingVeridianPageCollectionMetadata(issueId: String)
    extends VeridianIssuePageError

final case class InvalidVeridianPageCollectionEntry(
    issueId: String,
    pageOid: String,
) extends VeridianIssuePageError
