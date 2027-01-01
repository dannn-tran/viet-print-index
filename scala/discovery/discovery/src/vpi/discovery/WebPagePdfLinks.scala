package vpi.discovery

import java.io.StringReader
import java.net.URI
import java.nio.charset.StandardCharsets
import cats.effect.Async
import cats.syntax.all.*
import javax.swing.text.MutableAttributeSet
import javax.swing.text.html.HTML
import javax.swing.text.html.HTMLEditorKit
import javax.swing.text.html.parser.ParserDelegator
import scala.collection.mutable
import sttp.client3.*
import sttp.model.Uri

object WebPagePdfLinks:
  def enumerate[F[_]: Async](
      pageUrl: Uri,
      backend: SttpBackend[F, Any],
  ): F[Response[Either[String, Vector[String]]]] =
    SttpHttp.fetchText(backend, pageUrl, StandardCharsets.UTF_8).map { response =>
      response.copy(body = response.body.map { pageHtml =>
      val pdfUrls = mutable.LinkedHashSet.empty[String]
      val callback = new HTMLEditorKit.ParserCallback:
        override def handleStartTag(
            tag: HTML.Tag,
            attributes: MutableAttributeSet,
            position: Int,
        ): Unit =
          if tag == HTML.Tag.A then
            Option(attributes.getAttribute(HTML.Attribute.HREF))
              .map(_.toString)
              .filter(_.nonEmpty)
              .map(href => URI.create(pageUrl.toString).resolve(href))
              .filter(uri =>
                Option(uri.getPath)
                  .exists(_.toLowerCase(java.util.Locale.ROOT).endsWith(".pdf"))
              )
              .foreach(uri => pdfUrls.add(uri.toString))

      new ParserDelegator().parse(new StringReader(pageHtml), callback, true)
      pdfUrls.toVector
      })
    }
