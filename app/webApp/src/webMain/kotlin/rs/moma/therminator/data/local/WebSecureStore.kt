package rs.moma.therminator.data.local

import rs.moma.therminator.data.remote.RestApi
import kotlinx.browser.localStorage

private fun requestLogout(url: String): Unit = js("{ fetch(url, { method: 'POST' }).catch(function () {}); }")

class WebSecureStore : SecureStore {
    private val SESSION_KEY = "loggedIn"

    override suspend fun save(password: String) {
        localStorage.setItem(SESSION_KEY, "true")
    }

    override suspend fun load(): String? = localStorage.getItem(SESSION_KEY)?.let { "" }

    override suspend fun clear() {
        if (localStorage.getItem(SESSION_KEY) != null) requestLogout("${RestApi.BASE_URL}/logout")
        localStorage.removeItem(SESSION_KEY)
    }
}
