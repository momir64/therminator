package rs.moma.therminator

import androidx.compose.ui.window.ComposeViewport
import rs.moma.therminator.data.remote.RestApi
import org.koin.core.context.startKoin
import rs.moma.therminator.ui.theme.*
import org.w3c.dom.HTMLStyleElement
import kotlinx.browser.document
import rs.moma.therminator.di.*

private fun sendCookies(serverUrl: String): Unit = js(
    """{
        var original = globalThis.fetch;
        globalThis.fetch = function (input, init) {
            var url = String(input && input.url ? input.url : input);
            if (url.indexOf(serverUrl) === 0) init = Object.assign({}, init, { credentials: 'include' });
            return original(input, init);
        };
    }"""
)

fun main() {
    sendCookies(RestApi.BASE_URL)

    startKoin {
        modules(listOf(sharedModule, webModule))
    }

    setupColors()

    ComposeViewport("compose-root") {
        App(8)
    }
}

private fun setupColors() {
    val style = document.createElement("style") as HTMLStyleElement
    style.innerHTML = """
        :root {
          --toast-edge-color: ${OutlineColor.toCss()};
          --toast-bg-color: ${CardColor.toCss()};
          --bg-color: ${BackgroundColor.toCss()};
        }
    """.trimIndent()
    document.head!!.appendChild(style)
}