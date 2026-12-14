package com.openvibes.reelwell

import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale
import kotlin.math.roundToLong

data class User(val id: String, val email: String, val name: String, val role: String)

data class AuthStatus(val hasOwner: Boolean, val registration: String)

data class CollectionRef(val id: String, val slug: String, val title: String)

data class Take(
    val id: String,
    val projectId: String,
    val versionNum: Int,
    val label: String,
    val host: String,
    val path: String,
    val duration: Double,
    val width: Int,
    val height: Int,
    val fps: Double,
    val size: Long,
    val codec: String,
    val notes: String,
    val sourceTool: String,
    val starred: Boolean,
    val created: Double,
    val playable: Boolean,
    val availability: String,
    val streamUrl: String?,
    val posterUrl: String?,
) {
    /** "v3 · Colour pass" */
    val title: String get() = "v$versionNum · ${label.ifBlank { "Untitled" }}"
    val aspect: Float get() = if (width > 0 && height > 0) width.toFloat() / height else 16f / 9f
}

data class Project(
    val id: String,
    val slug: String,
    val title: String,
    val description: String,
    val tags: List<String>,
    val pinned: Boolean,
    val created: Double,
    val updated: Double,
    val takeCount: Int,
    val hosts: List<String>,
    val takes: List<Take>,
    val collections: List<CollectionRef>,
) {
    val latest: Take? get() = takes.firstOrNull()
    val cover: Take? get() = takes.firstOrNull { it.posterUrl != null }
}

data class Collection(
    val id: String,
    val slug: String,
    val title: String,
    val description: String,
    val projectCount: Int,
    val takeCount: Int,
    val covers: List<String>,
    val projects: List<Project> = emptyList(),
)

data class ActivityItem(
    val id: String,
    val at: Double,
    val via: String,
    val action: String,
    val target: String,
    val detail: String,
)

data class ApiKey(
    val id: String,
    val name: String,
    val prefix: String,
    val scope: String,
    val created: Double,
    val lastUsed: Double?,
)

object Parse {
    private fun JSONObject.str(k: String): String = if (isNull(k)) "" else optString(k, "")
    private fun JSONObject.strOrNull(k: String): String? = if (isNull(k)) null else optString(k).ifBlank { null }
    private fun JSONArray?.objects(): List<JSONObject> =
        if (this == null) emptyList() else (0 until length()).mapNotNull { optJSONObject(it) }
    private fun JSONArray?.strings(): List<String> =
        if (this == null) emptyList() else (0 until length()).map { optString(it) }.filter { it.isNotBlank() }

    fun user(o: JSONObject) = User(o.str("id"), o.str("email"), o.str("name"), o.str("role"))

    fun authStatus(o: JSONObject) = AuthStatus(o.optBoolean("has_owner"), o.str("registration").ifBlank { "closed" })

    fun take(o: JSONObject) = Take(
        id = o.str("id"),
        projectId = o.str("project_id"),
        versionNum = o.optInt("version_num", 1),
        label = o.str("label"),
        host = o.str("host").ifBlank { "pc" },
        path = o.str("path"),
        duration = o.optDouble("duration", 0.0).let { if (it.isNaN()) 0.0 else it },
        width = o.optInt("width", 0),
        height = o.optInt("height", 0),
        fps = o.optDouble("fps", 0.0).let { if (it.isNaN()) 0.0 else it },
        size = o.optLong("size", 0),
        codec = o.str("codec"),
        notes = o.str("notes"),
        sourceTool = o.str("source_tool"),
        starred = o.optBoolean("starred"),
        created = o.optDouble("created", 0.0),
        playable = o.optBoolean("playable"),
        availability = o.str("availability").ifBlank { if (o.optBoolean("playable")) "playable" else "missing" },
        streamUrl = o.strOrNull("stream_url"),
        posterUrl = o.strOrNull("poster_url"),
    )

    fun collectionRef(o: JSONObject) = CollectionRef(o.str("id"), o.str("slug"), o.str("title"))

    fun project(o: JSONObject) = Project(
        id = o.str("id"),
        slug = o.str("slug"),
        title = o.str("title"),
        description = o.str("description"),
        tags = o.optJSONArray("tags").strings(),
        pinned = o.optBoolean("pinned"),
        created = o.optDouble("created", 0.0),
        updated = o.optDouble("updated", 0.0),
        takeCount = o.optInt("take_count", 0),
        hosts = o.optJSONArray("hosts").strings(),
        takes = o.optJSONArray("takes").objects().map(::take),
        collections = o.optJSONArray("collections").objects().map(::collectionRef),
    )

    fun projects(o: JSONObject) = o.optJSONArray("projects").objects().map(::project)

    fun collection(o: JSONObject) = Collection(
        id = o.str("id"),
        slug = o.str("slug"),
        title = o.str("title"),
        description = o.str("description"),
        projectCount = o.optInt("project_count", 0),
        takeCount = o.optInt("take_count", 0),
        covers = o.optJSONArray("covers").strings(),
        projects = o.optJSONArray("projects").objects().map(::project),
    )

    fun collections(o: JSONObject) = o.optJSONArray("collections").objects().map(::collection)

    fun activity(o: JSONObject) = o.optJSONArray("activity").objects().map {
        ActivityItem(it.str("id"), it.optDouble("at", 0.0), it.str("via"), it.str("action"), it.str("target"), it.str("detail"))
    }

    fun keys(o: JSONObject) = o.optJSONArray("keys").objects().map {
        ApiKey(
            id = it.str("id"),
            name = it.str("name"),
            prefix = it.str("prefix"),
            scope = it.str("scope").ifBlank { "full" },
            created = it.optDouble("created", 0.0),
            lastUsed = if (it.isNull("last_used")) null else it.optDouble("last_used"),
        )
    }

    /** The server's error text: {"error":{"message"}} for Reelwell errors, {"detail"} for validation errors. */
    fun errorMessage(body: String, status: Int): String {
        val o = try { JSONObject(body) } catch (_: Exception) { null }
        val msg = o?.optJSONObject("error")?.optString("message").orEmpty()
        if (msg.isNotBlank()) return msg
        val detail = o?.opt("detail")
        if (detail is String && detail.isNotBlank()) return detail
        if (detail is JSONArray && detail.length() > 0) {
            val first = detail.optJSONObject(0)?.optString("msg").orEmpty()
            if (first.isNotBlank()) return first
        }
        return when (status) {
            401 -> "Sign in again."
            403 -> "Not allowed."
            404 -> "Not found."
            else -> "The server answered $status."
        }
    }
}

object Fmt {
    /** "http://100.64.0.1:8880/app/" → "http://100.64.0.1:8880". Adds http:// when no scheme is typed. */
    fun serverUrl(raw: String): String {
        var s = raw.trim()
        if (s.isEmpty()) return ""
        if (!s.startsWith("http://") && !s.startsWith("https://")) s = "http://$s"
        s = s.trimEnd('/')
        if (s.endsWith("/app")) s = s.removeSuffix("/app")
        return s.trimEnd('/')
    }

    /** The session token from a login response's Set-Cookie headers. */
    fun sessionFromCookies(headers: List<String>): String? {
        for (h in headers) {
            val first = h.substringBefore(';').trim()
            if (first.startsWith("reelwell_session=")) {
                return first.removePrefix("reelwell_session=").trim('"').ifBlank { null }
            }
        }
        return null
    }

    fun duration(seconds: Double): String {
        if (seconds <= 0 || seconds.isNaN()) return "0:00"
        val total = seconds.roundToLong()
        val h = total / 3600
        val m = (total % 3600) / 60
        val s = total % 60
        return if (h > 0) "%d:%02d:%02d".format(h, m, s) else "%d:%02d".format(m, s)
    }

    fun millis(ms: Long): String = duration(ms / 1000.0)

    fun size(bytes: Long): String {
        if (bytes <= 0) return ""
        val units = listOf("B", "KB", "MB", "GB", "TB")
        var v = bytes.toDouble()
        var i = 0
        while (v >= 1000 && i < units.lastIndex) { v /= 1000; i++ }
        return if (i == 0) "$bytes B" else if (v >= 100) "%.0f %s".format(v, units[i]) else "%.1f %s".format(v, units[i])
    }

    fun resolution(t: Take): String = if (t.width > 0 && t.height > 0) "${t.width}×${t.height}" else ""

    fun fps(f: Double): String = if (f <= 0) "" else if (f % 1.0 == 0.0) "${f.toInt()} fps" else "%.2f fps".format(f)

    fun host(h: String): String = when (h.lowercase()) {
        "pc" -> "PC"
        "mac" -> "Mac"
        "server" -> "Server"
        else -> h.replaceFirstChar { it.uppercase() }
    }

    fun ago(epochSeconds: Double, nowMs: Long = System.currentTimeMillis()): String {
        if (epochSeconds <= 0) return ""
        val diff = (nowMs / 1000.0 - epochSeconds).coerceAtLeast(0.0)
        return when {
            diff < 60 -> "just now"
            diff < 3600 -> "${(diff / 60).toInt()} min ago"
            diff < 86400 -> "${(diff / 3600).toInt()} h ago"
            diff < 86400 * 7 -> "${(diff / 86400).toInt()} d ago"
            else -> SimpleDateFormat("d MMM yyyy", Locale.getDefault()).format(Date((epochSeconds * 1000).toLong()))
        }
    }

    fun dayLabel(epochSeconds: Double, nowMs: Long = System.currentTimeMillis()): String {
        val cal = Calendar.getInstance().apply { timeInMillis = (epochSeconds * 1000).toLong() }
        val today = Calendar.getInstance().apply { timeInMillis = nowMs }
        val sameYear = cal.get(Calendar.YEAR) == today.get(Calendar.YEAR)
        val dayDiff = if (sameYear) today.get(Calendar.DAY_OF_YEAR) - cal.get(Calendar.DAY_OF_YEAR) else 99
        return when (dayDiff) {
            0 -> "Today"
            1 -> "Yesterday"
            else -> SimpleDateFormat(if (sameYear) "EEEE, d MMM" else "d MMM yyyy", Locale.getDefault()).format(cal.time)
        }
    }

    fun clock(epochSeconds: Double): String =
        SimpleDateFormat("HH:mm", Locale.getDefault()).format(Date((epochSeconds * 1000).toLong()))

    fun plural(n: Int, one: String, many: String = one + "s") = "$n ${if (n == 1) one else many}"

    fun tags(raw: String): List<String> =
        raw.split(',', ' ').map { it.trim().lowercase() }.filter { it.isNotEmpty() }.distinct()
}
