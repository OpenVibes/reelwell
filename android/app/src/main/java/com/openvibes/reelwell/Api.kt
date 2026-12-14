package com.openvibes.reelwell

import android.content.ContentResolver
import android.net.Uri
import android.provider.OpenableColumns
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okio.BufferedSink
import okio.source
import org.json.JSONArray
import org.json.JSONObject
import java.net.URLEncoder
import java.util.concurrent.TimeUnit

class ApiException(val status: Int, message: String) : Exception(message)

/** Talks to one Reelwell server. Every call reads its body on Dispatchers.IO. */
class ReelwellApi(val baseUrl: String, val token: String?) {

    /** Shared with Coil (posters) and ExoPlayer (streams), so every request carries the session. */
    val client: OkHttpClient = baseClient.newBuilder()
        .addInterceptor { chain ->
            val req = chain.request()
            val b = req.newBuilder().header("Accept", req.header("Accept") ?: "application/json")
            if (!token.isNullOrBlank() && req.url.toString().startsWith(baseUrl)) b.header("Authorization", "Bearer $token")
            chain.proceed(b.build())
        }
        .build()

    fun url(path: String): String = if (path.startsWith("http")) path else baseUrl + path

    private suspend fun call(method: String, path: String, body: JSONObject? = null): JSONObject = withContext(Dispatchers.IO) {
        val rb = body?.toString()?.toRequestBody(JSON)
            ?: if (method == "GET" || method == "DELETE") null else "{}".toRequestBody(JSON)
        val req = Request.Builder().url(url("/api/v1$path")).method(method, rb).build()
        client.newCall(req).execute().use { r ->
            val text = r.body?.string().orEmpty()
            if (!r.isSuccessful) throw ApiException(r.code, Parse.errorMessage(text, r.code))
            if (text.isBlank()) JSONObject() else JSONObject(text)
        }
    }

    private fun enc(s: String) = URLEncoder.encode(s, "UTF-8")

    suspend fun health(): JSONObject = call("GET", "/health")
    suspend fun authStatus(): AuthStatus = Parse.authStatus(call("GET", "/auth/status"))

    /** Signs in and returns the session token (the server sends it as a cookie). */
    suspend fun login(email: String, password: String, register: Boolean = false, name: String = ""): Pair<String, User> =
        withContext(Dispatchers.IO) {
            val body = JSONObject().put("email", email).put("password", password).put("name", name)
            val req = Request.Builder()
                .url(url(if (register) "/api/v1/auth/register" else "/api/v1/auth/login"))
                .post(body.toString().toRequestBody(JSON))
                .build()
            baseClient.newCall(req).execute().use { r ->
                val text = r.body?.string().orEmpty()
                if (!r.isSuccessful) throw ApiException(r.code, Parse.errorMessage(text, r.code))
                val tok = Fmt.sessionFromCookies(r.headers("Set-Cookie"))
                    ?: throw ApiException(500, "The server didn't send a session. Is this a Reelwell server?")
                tok to Parse.user(JSONObject(text).getJSONObject("user"))
            }
        }

    suspend fun logout() { runCatching { call("POST", "/auth/logout") } }
    suspend fun me(): User = Parse.user(call("GET", "/me").getJSONObject("user"))

    suspend fun projects(q: String = "", collection: String = ""): List<Project> {
        val qs = buildList {
            if (q.isNotBlank()) add("q=${enc(q)}")
            if (collection.isNotBlank()) add("collection=${enc(collection)}")
        }.joinToString("&")
        return Parse.projects(call("GET", "/projects" + if (qs.isEmpty()) "" else "?$qs"))
    }

    suspend fun project(ref: String): Project = Parse.project(call("GET", "/projects/${enc(ref)}").getJSONObject("project"))

    suspend fun createProject(title: String, description: String, tags: List<String>): Project =
        Parse.project(
            call("POST", "/projects", JSONObject().put("title", title).put("description", description).put("tags", JSONArray(tags)))
                .getJSONObject("project")
        )

    suspend fun updateProject(id: String, fields: JSONObject): Project =
        Parse.project(call("PATCH", "/projects/${enc(id)}", fields).getJSONObject("project"))

    suspend fun deleteProject(id: String) { call("DELETE", "/projects/${enc(id)}") }

    suspend fun collections(): List<Collection> = Parse.collections(call("GET", "/collections"))
    suspend fun collection(ref: String): Collection = Parse.collection(call("GET", "/collections/${enc(ref)}").getJSONObject("collection"))

    suspend fun createCollection(title: String, description: String): Collection =
        Parse.collection(call("POST", "/collections", JSONObject().put("title", title).put("description", description)).getJSONObject("collection"))

    suspend fun updateCollection(ref: String, title: String, description: String): Collection =
        Parse.collection(
            call("PATCH", "/collections/${enc(ref)}", JSONObject().put("title", title).put("description", description))
                .getJSONObject("collection")
        )

    suspend fun deleteCollection(ref: String) { call("DELETE", "/collections/${enc(ref)}") }

    suspend fun updateTake(id: String, fields: JSONObject): Take = Parse.take(call("PATCH", "/takes/${enc(id)}", fields).getJSONObject("take"))
    suspend fun deleteTake(id: String) { call("DELETE", "/takes/${enc(id)}") }
    suspend fun restoreTake(id: String): Take = Parse.take(call("POST", "/takes/${enc(id)}/restore").getJSONObject("take"))

    suspend fun activity(limit: Int = 100): List<ActivityItem> = Parse.activity(call("GET", "/activity?limit=$limit"))

    suspend fun keys(): List<ApiKey> = Parse.keys(call("GET", "/keys"))
    suspend fun createKey(name: String, readOnly: Boolean): String =
        call("POST", "/keys", JSONObject().put("name", name).put("scope", if (readOnly) "read" else "full")).getString("key")
    suspend fun deleteKey(id: String) { call("DELETE", "/keys/${enc(id)}") }

    /** Uploads a video from the phone as a new take. [progress] gets 0..1. */
    suspend fun upload(
        resolver: ContentResolver,
        uri: Uri,
        project: String,
        label: String,
        notes: String,
        progress: (Float) -> Unit,
    ): Take = withContext(Dispatchers.IO) {
        var name = "video.mp4"
        var length = -1L
        resolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null)?.use { c ->
            if (c.moveToFirst()) {
                c.getString(0)?.let { if (it.isNotBlank()) name = it }
                if (!c.isNull(1)) length = c.getLong(1)
            }
        }
        val type = resolver.getType(uri)?.toMediaTypeOrNull() ?: "video/mp4".toMediaType()
        val fileBody = object : RequestBody() {
            override fun contentType() = type
            override fun contentLength() = length
            override fun writeTo(sink: BufferedSink) {
                val input = resolver.openInputStream(uri) ?: throw ApiException(0, "Couldn't open that video.")
                input.source().use { src ->
                    var sent = 0L
                    val buf = okio.Buffer()
                    while (true) {
                        val n = src.read(buf, 256 * 1024L)
                        if (n == -1L) break
                        sink.write(buf, n)
                        sent += n
                        if (length > 0) progress((sent.toFloat() / length).coerceIn(0f, 1f))
                    }
                }
            }
        }
        val form = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("project", project)
            .addFormDataPart("label", label)
            .addFormDataPart("notes", notes)
            .addFormDataPart("file", name, fileBody)
            .build()
        val req = Request.Builder().url(url("/api/v1/takes/upload")).post(form).build()
        uploadClient(client).newCall(req).execute().use { r ->
            val text = r.body?.string().orEmpty()
            if (!r.isSuccessful) throw ApiException(r.code, Parse.errorMessage(text, r.code))
            Parse.take(JSONObject(text).getJSONObject("take"))
        }
    }

    companion object {
        private val JSON = "application/json; charset=utf-8".toMediaType()
        val baseClient: OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(8, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .build()

        private fun uploadClient(c: OkHttpClient) = c.newBuilder()
            .writeTimeout(10, TimeUnit.MINUTES)
            .readTimeout(10, TimeUnit.MINUTES)
            .build()
    }
}
