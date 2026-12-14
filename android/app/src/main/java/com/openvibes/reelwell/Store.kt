package com.openvibes.reelwell

import android.app.Application
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.annotation.OptIn
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.media3.common.MediaItem
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.okhttp.OkHttpDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import coil.ImageLoader
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

enum class Tab { PROJECTS, COLLECTIONS, ACTIVITY, YOU }

enum class RoomMode { WATCH, COMPARE }

sealed interface Route {
    data class ProjectPage(val ref: String) : Route
    data class CollectionPage(val ref: String) : Route
}

data class Toast(val text: String, val undoTakeId: String? = null, val id: Long = System.nanoTime())

data class Upload(val project: String, val label: String, val progress: Float = 0f, val error: String? = null, val done: Boolean = false)

data class UiState(
    val serverUrl: String = "",
    val token: String = "",
    val user: User? = null,
    val booting: Boolean = false,
    val bootError: String? = null,
    // sign-in
    val status: AuthStatus? = null,
    val signingIn: Boolean = false,
    val signInError: String? = null,
    // navigation
    val tab: Tab = Tab.PROJECTS,
    val stack: List<Route> = emptyList(),
    // projects
    val projects: List<Project> = emptyList(),
    val projectsLoaded: Boolean = false,
    val loadingProjects: Boolean = false,
    val query: String = "",
    val filter: String = "", // collection slug, "" = all
    // collections
    val collections: List<Collection> = emptyList(),
    val collectionsLoaded: Boolean = false,
    val loadingCollections: Boolean = false,
    val openCollection: Collection? = null,
    // project room
    val openProject: Project? = null,
    val loadingProject: Boolean = false,
    val projectError: String? = null,
    val mode: RoomMode = RoomMode.WATCH,
    val activeTakeId: String? = null,
    val compareIds: List<String> = emptyList(),
    val compareSoundFrom: Int = 0,
    val fullscreen: Boolean = false,
    // activity + you
    val activity: List<ActivityItem> = emptyList(),
    val loadingActivity: Boolean = false,
    val keys: List<ApiKey> = emptyList(),
    val newKey: String? = null,
    // misc
    val upload: Upload? = null,
    val toast: Toast? = null,
    val pendingOpen: String = "",
) {
    val signedIn: Boolean get() = token.isNotBlank() && user != null
    val route: Route? get() = stack.lastOrNull()
    val activeTake: Take? get() = openProject?.takes?.let { ts -> ts.firstOrNull { it.id == activeTakeId } ?: ts.firstOrNull() }
}

@OptIn(UnstableApi::class)
class Store(app: Application) : AndroidViewModel(app) {
    private val prefs = app.getSharedPreferences("reelwell", Context.MODE_PRIVATE)
    private val _s = MutableStateFlow(
        UiState(serverUrl = prefs.getString("server", "").orEmpty(), token = prefs.getString("token", "").orEmpty())
    )
    val state: StateFlow<UiState> = _s.asStateFlow()

    var api: ReelwellApi? = null
        private set
    var images: ImageLoader? = null
        private set

    /** One player for Watch, two for Compare. Owned here so they survive rotation and fullscreen. */
    var mainPlayer: ExoPlayer? = null
        private set
    var compareA: ExoPlayer? = null
        private set
    var compareB: ExoPlayer? = null
        private set

    private var searchJob: Job? = null
    private var hookApplied = false

    init {
        val s = _s.value
        if (s.serverUrl.isNotBlank() && s.token.isNotBlank()) {
            useApi(ReelwellApi(s.serverUrl, s.token))
            viewModelScope.launch { resume() }
        }
    }

    private fun set(f: (UiState) -> UiState) = _s.update(f)

    private fun useApi(a: ReelwellApi?) {
        releasePlayers()
        api = a
        images = a?.let { ImageLoader.Builder(getApplication()).okHttpClient(it.client).crossfade(true).build() }
    }

    private suspend fun resume() {
        val a = api ?: return
        set { it.copy(booting = true, bootError = null) }
        try {
            val u = a.me()
            set { it.copy(user = u, booting = false) }
            refreshProjects()
            refreshCollections()
        } catch (e: ApiException) {
            if (e.status == 401) signOutLocal() else set { it.copy(booting = false, bootError = e.message) }
        } catch (e: Exception) {
            set { it.copy(booting = false, bootError = "Can't reach ${a.baseUrl}. Is Tailscale on? (${e.message})") }
        }
    }

    fun retry() { viewModelScope.launch { resume() } }

    // ---------------------------------------------------------------- sign in

    fun checkServer(raw: String) {
        val url = Fmt.serverUrl(raw)
        if (url.isBlank()) return
        viewModelScope.launch {
            set { it.copy(serverUrl = url, signingIn = true, signInError = null, status = null) }
            try {
                val a = ReelwellApi(url, null)
                val h = a.health()
                if (h.optString("app") != "reelwell") throw ApiException(0, "That address answers, but it isn't a Reelwell server.")
                val st = a.authStatus()
                set { it.copy(status = st, signingIn = false) }
            } catch (e: Exception) {
                set { it.copy(signingIn = false, signInError = e.message ?: "Can't reach that server.") }
            }
        }
    }

    fun serverEdited() = set { it.copy(status = null, signInError = null) }

    fun signIn(raw: String, email: String, password: String, register: Boolean, name: String = "") {
        val url = Fmt.serverUrl(raw)
        if (url.isBlank() || email.isBlank() || password.isBlank()) {
            set { it.copy(signInError = "Enter the server, your email and password.") }
            return
        }
        viewModelScope.launch { doSignIn(url, email.trim(), password, register, name.trim()) }
    }

    private suspend fun doSignIn(url: String, email: String, password: String, register: Boolean, name: String): Boolean {
        set { it.copy(serverUrl = url, signingIn = true, signInError = null) }
        return try {
            val (tok, user) = ReelwellApi(url, null).login(email, password, register, name)
            prefs.edit().putString("server", url).putString("token", tok).apply()
            useApi(ReelwellApi(url, tok))
            set { UiState(serverUrl = url, token = tok, user = user) }
            refreshProjects()
            refreshCollections()
            true
        } catch (e: Exception) {
            set { it.copy(signingIn = false, signInError = e.message ?: "Sign in failed.") }
            false
        }
    }

    fun signOut() {
        val a = api
        viewModelScope.launch {
            a?.logout()
            signOutLocal()
        }
    }

    private fun signOutLocal() {
        prefs.edit().remove("token").apply()
        useApi(null)
        set { UiState(serverUrl = it.serverUrl) }
    }

    // ---------------------------------------------------------------- navigation

    fun selectTab(t: Tab) {
        pauseAll()
        set { it.copy(tab = t, stack = emptyList(), fullscreen = false) }
        when (t) {
            Tab.PROJECTS -> if (!_s.value.projectsLoaded) refreshProjects()
            Tab.COLLECTIONS -> refreshCollections()
            Tab.ACTIVITY -> refreshActivity()
            Tab.YOU -> refreshKeys()
        }
    }

    fun openProject(ref: String) {
        pauseAll()
        set {
            it.copy(
                stack = it.stack + Route.ProjectPage(ref), openProject = null, projectError = null,
                mode = RoomMode.WATCH, activeTakeId = null, compareIds = emptyList(), fullscreen = false,
            )
        }
        loadProject(ref, fresh = true)
    }

    fun openCollection(ref: String) {
        pauseAll()
        set { it.copy(stack = it.stack + Route.CollectionPage(ref), openCollection = null) }
        loadCollection(ref)
    }

    /** Back: leaves fullscreen first, then pops a page. Returns false when there's nothing to go back to. */
    fun back(): Boolean {
        val s = _s.value
        if (s.fullscreen) { set { it.copy(fullscreen = false) }; return true }
        if (s.stack.isEmpty()) {
            if (s.tab != Tab.PROJECTS) { selectTab(Tab.PROJECTS); return true }
            return false
        }
        pauseAll()
        val rest = s.stack.dropLast(1)
        set { it.copy(stack = rest, openProject = null) }
        when (val r = rest.lastOrNull()) {
            is Route.ProjectPage -> loadProject(r.ref, fresh = true)
            is Route.CollectionPage -> loadCollection(r.ref)
            null -> {
                refreshProjects()
                if (s.tab == Tab.COLLECTIONS) refreshCollections()
            }
        }
        return true
    }

    // ---------------------------------------------------------------- projects

    fun setQuery(q: String) {
        set { it.copy(query = q) }
        searchJob?.cancel()
        searchJob = viewModelScope.launch { delay(300); refreshProjects() }
    }

    fun setFilter(slug: String) {
        set { it.copy(filter = if (it.filter == slug) "" else slug) }
        refreshProjects()
    }

    fun refreshProjects() {
        val a = api ?: return
        viewModelScope.launch {
            set { it.copy(loadingProjects = true) }
            try {
                val s = _s.value
                val list = a.projects(s.query, s.filter)
                set { it.copy(projects = list, projectsLoaded = true, loadingProjects = false) }
            } catch (e: Exception) {
                fail(e); set { it.copy(loadingProjects = false) }
            }
        }
    }

    private fun loadProject(ref: String, fresh: Boolean = false) {
        val a = api ?: return
        viewModelScope.launch {
            set { it.copy(loadingProject = true) }
            try {
                val p = a.project(ref)
                set { s ->
                    val ids = p.takes.map { it.id }
                    val active = s.activeTakeId?.takeIf { it in ids } ?: p.takes.firstOrNull { it.playable }?.id ?: p.takes.firstOrNull()?.id
                    val cmp = s.compareIds.filter { it in ids }.ifEmpty { p.takes.filter { it.playable }.take(2).map { it.id } }
                    s.copy(openProject = p, loadingProject = false, projectError = null, activeTakeId = active, compareIds = cmp)
                }
                if (fresh) preparePlayers()
            } catch (e: Exception) {
                set { it.copy(loadingProject = false, projectError = e.message ?: "Couldn't open this project.") }
            }
        }
    }

    fun reloadProject() { _s.value.openProject?.let { loadProject(it.id) } }

    fun createProject(title: String, description: String, tags: String) {
        val a = api ?: return
        viewModelScope.launch {
            try {
                val p = a.createProject(title.trim(), description.trim(), Fmt.tags(tags))
                refreshProjects()
                openProject(p.slug)
            } catch (e: Exception) { fail(e) }
        }
    }

    fun updateProject(fields: JSONObject, message: String? = null) {
        val a = api ?: return
        val p = _s.value.openProject ?: return
        viewModelScope.launch {
            try {
                val np = a.updateProject(p.id, fields)
                set { it.copy(openProject = np) }
                message?.let { toast(it) }
                refreshProjects()
            } catch (e: Exception) { fail(e) }
        }
    }

    fun editProject(title: String, description: String, tags: String) = updateProject(
        JSONObject().put("title", title.trim()).put("description", description.trim()).put("tags", JSONArray(Fmt.tags(tags))),
        "Saved",
    )

    fun togglePin() {
        val p = _s.value.openProject ?: return
        updateProject(JSONObject().put("pinned", !p.pinned), if (p.pinned) "Unpinned" else "Pinned to the top")
    }

    /** Sets the open project's collections; names that don't exist yet become new collections. */
    fun setProjectCollections(refs: List<String>) {
        updateProject(JSONObject().put("collections", JSONArray(refs)), "Collections updated")
        viewModelScope.launch { delay(400); refreshCollections() }
    }

    fun deleteProject() {
        val a = api ?: return
        val p = _s.value.openProject ?: return
        viewModelScope.launch {
            try {
                a.deleteProject(p.id)
                toast("Deleted ${p.title}")
                back()
                refreshCollections()
            } catch (e: Exception) { fail(e) }
        }
    }

    // ---------------------------------------------------------------- takes

    fun selectTake(id: String) {
        val s = _s.value
        if (s.activeTakeId == id) return
        val keepAt = mainPlayer?.currentPosition ?: 0L
        val wasPlaying = mainPlayer?.isPlaying == true
        set { it.copy(activeTakeId = id) }
        // Same moment in the other cut: the point of keeping versions side by side.
        loadMain(keepAt, wasPlaying)
    }

    fun toggleStar(t: Take) {
        val a = api ?: return
        viewModelScope.launch {
            try {
                a.updateTake(t.id, JSONObject().put("starred", !t.starred))
                reloadProject()
            } catch (e: Exception) { fail(e) }
        }
    }

    fun editTake(t: Take, label: String, notes: String) {
        val a = api ?: return
        viewModelScope.launch {
            try {
                a.updateTake(t.id, JSONObject().put("label", label.trim()).put("notes", notes.trim()))
                toast("Saved")
                reloadProject()
            } catch (e: Exception) { fail(e) }
        }
    }

    fun deleteTake(t: Take) {
        val a = api ?: return
        viewModelScope.launch {
            try {
                if (_s.value.activeTakeId == t.id) { mainPlayer?.stop(); set { it.copy(activeTakeId = null) } }
                a.deleteTake(t.id)
                set { it.copy(toast = Toast("Moved ${t.title} to the trash", undoTakeId = t.id)) }
                reloadProject()
                preparePlayersSoon()
            } catch (e: Exception) { fail(e) }
        }
    }

    fun undoDelete(takeId: String) {
        val a = api ?: return
        viewModelScope.launch {
            try {
                a.restoreTake(takeId)
                set { it.copy(toast = null) }
                reloadProject()
                preparePlayersSoon()
            } catch (e: Exception) { fail(e) }
        }
    }

    fun startUpload(uri: Uri, label: String, notes: String) {
        val a = api ?: return
        val p = _s.value.openProject ?: return
        if (_s.value.upload?.let { !it.done && it.error == null } == true) return
        set { it.copy(upload = Upload(p.title, label.ifBlank { "Phone upload" })) }
        viewModelScope.launch {
            try {
                var last = 0f
                val tk = a.upload(getApplication<Application>().contentResolver, uri, p.id, label.trim(), notes.trim()) { f ->
                    if (f - last >= 0.01f || f >= 1f) { last = f; set { s -> s.copy(upload = s.upload?.copy(progress = f)) } }
                }
                set { it.copy(upload = it.upload?.copy(progress = 1f, done = true), activeTakeId = tk.id) }
                toast("Added ${tk.title}")
                if (_s.value.openProject?.id == p.id) { loadProject(p.id); preparePlayersSoon() }
                refreshProjects()
                delay(2500)
                set { if (it.upload?.done == true) it.copy(upload = null) else it }
            } catch (e: Exception) {
                set { it.copy(upload = it.upload?.copy(error = e.message ?: "Upload failed")) }
            }
        }
    }

    fun dismissUpload() = set { it.copy(upload = null) }

    // ---------------------------------------------------------------- players

    private fun newPlayer(): ExoPlayer {
        val a = api!!
        val ds = OkHttpDataSource.Factory(a.client)
        return ExoPlayer.Builder(getApplication())
            .setMediaSourceFactory(DefaultMediaSourceFactory(getApplication<Application>()).setDataSourceFactory(ds))
            .build()
    }

    private fun item(t: Take?): MediaItem? {
        val a = api ?: return null
        val u = t?.takeIf { it.playable }?.streamUrl ?: return null
        return MediaItem.Builder().setUri(a.url(u)).setMediaId(t.id).build()
    }

    private fun preparePlayersSoon() { viewModelScope.launch { delay(600); preparePlayers() } }

    private fun preparePlayers() {
        if (api == null) return
        if (_s.value.mode == RoomMode.WATCH) loadMain(0, false) else loadCompare()
    }

    fun ensureMainPlayer(): ExoPlayer? {
        if (api == null) return null
        return mainPlayer ?: newPlayer().also { mainPlayer = it }
    }

    private fun loadMain(positionMs: Long, play: Boolean) {
        val p = ensureMainPlayer() ?: return
        val t = _s.value.activeTake
        val it = item(t)
        if (it == null) { p.stop(); p.clearMediaItems(); return }
        if (p.currentMediaItem?.mediaId == t?.id) return
        val dur = ((t?.duration ?: 0.0) * 1000).toLong()
        p.setMediaItem(it, if (dur > 0) positionMs.coerceIn(0, (dur - 500).coerceAtLeast(0)) else positionMs)
        p.prepare()
        p.playWhenReady = play
    }

    fun setMode(m: RoomMode) {
        pauseAll()
        set { it.copy(mode = m) }
        if (m == RoomMode.WATCH) loadMain(0, false) else loadCompare()
    }

    fun ensureComparePlayers(): Pair<ExoPlayer, ExoPlayer>? {
        if (api == null) return null
        val a = compareA ?: newPlayer().also { compareA = it }
        val b = compareB ?: newPlayer().also { compareB = it }
        return a to b
    }

    private fun loadCompare() {
        val (a, b) = ensureComparePlayers() ?: return
        val takes = _s.value.openProject?.takes.orEmpty()
        val ids = _s.value.compareIds
        listOf(a to ids.getOrNull(0), b to ids.getOrNull(1)).forEach { (pl, id) ->
            val t = takes.firstOrNull { it.id == id }
            val mi = item(t)
            if (mi == null) { pl.stop(); pl.clearMediaItems() }
            else if (pl.currentMediaItem?.mediaId != t?.id) { pl.setMediaItem(mi); pl.prepare(); pl.playWhenReady = false }
        }
        applyCompareSound()
    }

    /** Picks which take sits in slot [slot] (0 = top, 1 = bottom). */
    fun setCompareSlot(slot: Int, takeId: String) {
        set { s ->
            val ids = s.compareIds.toMutableList()
            while (ids.size < 2) ids.add("")
            val other = 1 - slot
            if (ids[other] == takeId) ids[other] = ids[slot]
            ids[slot] = takeId
            s.copy(compareIds = ids.filter { it.isNotBlank() })
        }
        loadCompare()
    }

    fun setCompareSound(slot: Int) {
        set { it.copy(compareSoundFrom = slot) }
        applyCompareSound()
    }

    private fun applyCompareSound() {
        val slot = _s.value.compareSoundFrom
        compareA?.volume = if (slot == 0) 1f else 0f
        compareB?.volume = if (slot == 1) 1f else 0f
    }

    fun comparePlayPause() {
        val (a, b) = ensureComparePlayers() ?: return
        val playing = a.isPlaying || b.isPlaying
        if (playing) { a.pause(); b.pause() } else {
            // Line both up on the top player's clock before starting.
            val at = a.currentPosition
            if (b.mediaItemCount > 0) b.seekTo(at.coerceAtMost(maxOf(b.duration, 0)))
            if (a.playbackState == Player.STATE_ENDED) { a.seekTo(0); b.seekTo(0) }
            a.play(); b.play()
        }
    }

    fun compareSeek(ms: Long) {
        listOfNotNull(compareA, compareB).forEach { p ->
            if (p.mediaItemCount > 0) p.seekTo(if (p.duration > 0) ms.coerceAtMost(p.duration) else ms)
        }
    }

    fun compareStep(deltaMs: Long) {
        val a = compareA ?: return
        compareSeek((a.currentPosition + deltaMs).coerceAtLeast(0))
    }

    fun setFullscreen(on: Boolean) = set { it.copy(fullscreen = on) }

    fun pauseAll() { listOfNotNull(mainPlayer, compareA, compareB).forEach { it.pause() } }

    private fun releasePlayers() {
        listOfNotNull(mainPlayer, compareA, compareB).forEach { it.release() }
        mainPlayer = null; compareA = null; compareB = null
    }

    override fun onCleared() { releasePlayers() }

    // ---------------------------------------------------------------- collections

    fun refreshCollections() {
        val a = api ?: return
        viewModelScope.launch {
            set { it.copy(loadingCollections = true) }
            try {
                val list = a.collections()
                set { it.copy(collections = list, collectionsLoaded = true, loadingCollections = false) }
            } catch (e: Exception) { fail(e); set { it.copy(loadingCollections = false) } }
        }
    }

    private fun loadCollection(ref: String) {
        val a = api ?: return
        viewModelScope.launch {
            try { set { it.copy(openCollection = null) }; val c = a.collection(ref); set { it.copy(openCollection = c) } }
            catch (e: Exception) { fail(e) }
        }
    }

    fun createCollection(title: String, description: String) {
        val a = api ?: return
        viewModelScope.launch {
            try {
                val c = a.createCollection(title.trim(), description.trim())
                refreshCollections()
                openCollection(c.slug)
            } catch (e: Exception) { fail(e) }
        }
    }

    fun editCollection(title: String, description: String) {
        val a = api ?: return
        val c = _s.value.openCollection ?: return
        viewModelScope.launch {
            try {
                val nc = a.updateCollection(c.id, title.trim(), description.trim())
                set { it.copy(openCollection = nc) }
                toast("Saved")
                refreshCollections()
            } catch (e: Exception) { fail(e) }
        }
    }

    fun deleteCollection() {
        val a = api ?: return
        val c = _s.value.openCollection ?: return
        viewModelScope.launch {
            try {
                a.deleteCollection(c.id)
                toast("Deleted ${c.title}. Its projects are still in Projects.")
                if (_s.value.filter == c.slug) set { it.copy(filter = "") }
                back()
                refreshCollections()
            } catch (e: Exception) { fail(e) }
        }
    }

    // ---------------------------------------------------------------- activity + keys

    fun refreshActivity() {
        val a = api ?: return
        viewModelScope.launch {
            set { it.copy(loadingActivity = true) }
            try { val list = a.activity(150); set { it.copy(activity = list, loadingActivity = false) } }
            catch (e: Exception) { fail(e); set { it.copy(loadingActivity = false) } }
        }
    }

    fun refreshKeys() {
        val a = api ?: return
        viewModelScope.launch { try { val k = a.keys(); set { it.copy(keys = k) } } catch (e: Exception) { fail(e) } }
    }

    fun createKey(name: String, readOnly: Boolean) {
        val a = api ?: return
        viewModelScope.launch {
            try { val raw = a.createKey(name.trim().ifBlank { "Phone" }, readOnly); set { it.copy(newKey = raw) }; refreshKeys() }
            catch (e: Exception) { fail(e) }
        }
    }

    fun clearNewKey() = set { it.copy(newKey = null) }

    fun deleteKey(k: ApiKey) {
        val a = api ?: return
        viewModelScope.launch {
            try { a.deleteKey(k.id); toast("Revoked ${k.name}"); refreshKeys() } catch (e: Exception) { fail(e) }
        }
    }

    // ---------------------------------------------------------------- toasts

    fun toast(text: String) = set { it.copy(toast = Toast(text)) }
    fun clearToast(id: Long) = set { if (it.toast?.id == id) it.copy(toast = null) else it }

    private fun fail(e: Exception) {
        if (e is ApiException && e.status == 401) { signOutLocal(); set { it.copy(signInError = "Your session ended. Sign in again.") }; return }
        toast(e.message ?: "Something went wrong.")
    }

    // ---------------------------------------------------------------- debug test hooks

    /**
     * Debug builds only: --es test_server URL --es test_email … --es test_password … --es test_open TARGET
     * TARGET: projects | collections | activity | you | signin | new-project | new-collection |
     *         project:first | project:<slug> | compare:first | full:first | collection:first | collection:<slug> |
     *         edit:first | takes:first | upload:first | collections:first  (any project target takes a slug instead of "first")
     */
    fun applyTestHook(intent: Intent?) {
        if (!BuildConfig.DEBUG || hookApplied || intent == null) return
        val server = intent.getStringExtra("test_server")?.trim().orEmpty()
        val open = intent.getStringExtra("test_open")?.trim().orEmpty()
        if (server.isEmpty() && open.isEmpty()) return
        hookApplied = true
        val email = intent.getStringExtra("test_email").orEmpty()
        val password = intent.getStringExtra("test_password").orEmpty()
        viewModelScope.launch {
            if (open == "signin") {
                signOutLocal()
                if (server.isNotEmpty()) set { it.copy(serverUrl = Fmt.serverUrl(server)) }
                return@launch
            }
            if (server.isNotEmpty() && email.isNotEmpty()) {
                if (!doSignIn(Fmt.serverUrl(server), email, password, false, "")) return@launch
            }
            if (open.isNotEmpty()) runTestOpen(open)
        }
    }

    private suspend fun runTestOpen(open: String) {
        val a = api ?: return
        suspend fun firstProject(): String = a.projects().firstOrNull()?.slug.orEmpty()
        suspend fun firstCollection(): String = a.collections().firstOrNull()?.slug.orEmpty()
        when {
            open == "projects" -> selectTab(Tab.PROJECTS)
            open == "collections" -> selectTab(Tab.COLLECTIONS)
            open == "activity" -> selectTab(Tab.ACTIVITY)
            open == "you" || open == "settings" -> selectTab(Tab.YOU)
            open == "new-project" -> set { it.copy(pendingOpen = "new-project") }
            open == "new-collection" -> { selectTab(Tab.COLLECTIONS); set { it.copy(pendingOpen = "new-collection") } }
            open.startsWith("collection:") -> {
                val ref = open.removePrefix("collection:").let { if (it == "first") firstCollection() else it }
                selectTab(Tab.COLLECTIONS); openCollection(ref)
            }
            open.contains(":") -> {
                val (what, ref0) = open.split(":", limit = 2)
                val ref = if (ref0 == "first") firstProject() else ref0
                openProject(ref)
                when (what) {
                    "compare" -> { delay(1200); setMode(RoomMode.COMPARE) }
                    "full" -> { delay(1200); mainPlayer?.play(); setFullscreen(true) }
                    "edit" -> { delay(1200); set { it.copy(pendingOpen = "edit-project") } }
                    "takes" -> { delay(1200); set { it.copy(pendingOpen = "take-menu") } }
                    "upload" -> { delay(1200); set { it.copy(pendingOpen = "upload") } }
                    "collections" -> { delay(1200); set { it.copy(pendingOpen = "project-collections") } }
                }
            }
        }
    }

    fun consumePendingOpen() = set { it.copy(pendingOpen = "") }
}
