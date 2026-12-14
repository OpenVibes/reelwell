package com.openvibes.reelwell

import android.net.Uri
import android.view.ViewGroup
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.annotation.OptIn
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.CollectionsBookmark
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Forward5
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.PushPin
import androidx.compose.material.icons.filled.Replay5
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.StarBorder
import androidx.compose.material.icons.automirrored.filled.VolumeUp
import androidx.compose.material.icons.automirrored.filled.VolumeOff
import androidx.compose.material.icons.outlined.CloudUpload
import androidx.compose.material.icons.outlined.Laptop
import androidx.compose.material.icons.outlined.VideoLibrary
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.ui.AspectRatioFrameLayout
import androidx.media3.ui.PlayerView
import kotlinx.coroutines.delay

// ------------------------------------------------------------------ player views

@OptIn(UnstableApi::class)
@Composable
fun VideoView(
    player: ExoPlayer?,
    modifier: Modifier,
    controls: Boolean = true,
    fullscreen: Boolean = false,
    onFullscreen: ((Boolean) -> Unit)? = null,
) {
    AndroidView(
        factory = { ctx ->
            PlayerView(ctx).apply {
                layoutParams = ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
                setShutterBackgroundColor(android.graphics.Color.BLACK)
                setShowBuffering(PlayerView.SHOW_BUFFERING_WHEN_PLAYING)
                resizeMode = AspectRatioFrameLayout.RESIZE_MODE_FIT
                setShowNextButton(false)
                setShowPreviousButton(false)
                controllerAutoShow = true
            }
        },
        update = { v ->
            v.useController = controls
            if (v.player !== player) v.player = player
            if (onFullscreen != null) {
                v.setFullscreenButtonClickListener { on -> onFullscreen(on) }
                v.setFullscreenButtonState(fullscreen)
            }
        },
        onRelease = { it.player = null },
        modifier = modifier.background(Rw.black),
    )
}

@Composable
fun FullscreenPlayer(store: Store, s: UiState) {
    val player = remember(store.api) { store.ensureMainPlayer() }
    Box(Modifier.fillMaxSize().background(Rw.black)) {
        VideoView(player, Modifier.fillMaxSize(), fullscreen = true, onFullscreen = { store.setFullscreen(it) })
    }
}

// ------------------------------------------------------------------ project room

@kotlin.OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun ProjectRoom(store: Store, s: UiState) {
    val p = s.openProject
    val ctx = LocalContext.current
    var menu by remember { mutableStateOf(false) }
    var edit by remember { mutableStateOf(false) }
    var colls by remember { mutableStateOf(false) }
    var delete by remember { mutableStateOf(false) }
    var takeSheet by remember { mutableStateOf<Take?>(null) }
    var editTake by remember { mutableStateOf<Take?>(null) }
    var deleteTake by remember { mutableStateOf<Take?>(null) }
    var picked by remember { mutableStateOf<Uri?>(null) }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri -> if (uri != null) picked = uri }

    LaunchedEffect(s.pendingOpen, p?.id) {
        if (p == null) return@LaunchedEffect
        when (s.pendingOpen) {
            "edit-project" -> edit = true
            "project-collections" -> colls = true
            "take-menu" -> takeSheet = s.activeTake
            "upload" -> picker.launch("video/*")
            else -> return@LaunchedEffect
        }
        store.consumePendingOpen()
    }

    if (p == null) {
        Column(Modifier.fillMaxSize()) {
            TopTitle("Project", onBack = { store.back() })
            Box(Modifier.fillMaxWidth().padding(48.dp), contentAlignment = Alignment.Center) {
                if (s.projectError != null) Text(s.projectError, color = Rw.bad) else CircularProgressIndicator(color = Rw.accent)
            }
        }
        return
    }

    val playable = p.takes.filter { it.playable }
    LazyColumn(contentPadding = PaddingValues(bottom = 32.dp), modifier = Modifier.fillMaxSize().navigationBarsPadding()) {
        item(key = "head") {
            Column {
                TopTitle(p.title, "${Fmt.plural(p.takes.size, "take")} · updated ${Fmt.ago(p.updated)}", onBack = { store.back() }) {
                    Box {
                        IconButton(onClick = { menu = true }) { Icon(Icons.Filled.MoreVert, "More") }
                        DropdownMenu(menu, { menu = false }, containerColor = Rw.panel2) {
                            DropdownMenuItem(text = { Text("Edit details") }, leadingIcon = { Icon(Icons.Filled.Edit, null) }, onClick = { menu = false; edit = true })
                            DropdownMenuItem(text = { Text(if (p.pinned) "Unpin" else "Pin to top") }, leadingIcon = { Icon(Icons.Filled.PushPin, null) }, onClick = { menu = false; store.togglePin() })
                            DropdownMenuItem(text = { Text("Collections") }, leadingIcon = { Icon(Icons.Filled.CollectionsBookmark, null) }, onClick = { menu = false; colls = true })
                            DropdownMenuItem(text = { Text("Delete project", color = Rw.bad) }, leadingIcon = { Icon(Icons.Filled.Delete, null, tint = Rw.bad) }, onClick = { menu = false; delete = true })
                        }
                    }
                }
                if (p.description.isNotBlank() || p.tags.isNotEmpty() || p.collections.isNotEmpty()) {
                    Column(Modifier.padding(horizontal = 18.dp).padding(bottom = 10.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        if (p.description.isNotBlank()) Text(p.description, color = Rw.soft, style = MaterialTheme.typography.bodyMedium)
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                            p.collections.forEach { c ->
                                Text(
                                    c.title, style = MaterialTheme.typography.labelMedium, color = Rw.accent2,
                                    modifier = Modifier.clip(SmallCorner).background(Color(0xFF0F2721)).clickable { store.openCollection(c.slug) }.padding(horizontal = 8.dp, vertical = 4.dp),
                                )
                            }
                            p.tags.forEach { Text("#$it", style = MaterialTheme.typography.labelMedium, color = Rw.dim, modifier = Modifier.padding(horizontal = 2.dp, vertical = 4.dp)) }
                        }
                    }
                }
                if (playable.size >= 2) {
                    Row(Modifier.padding(horizontal = 14.dp).padding(bottom = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Pill("Watch", s.mode == RoomMode.WATCH, { store.setMode(RoomMode.WATCH) })
                        Pill("Compare ${playable.size}", s.mode == RoomMode.COMPARE, { store.setMode(RoomMode.COMPARE) })
                    }
                }
            }
        }

        if (p.takes.isEmpty()) {
            item(key = "empty") {
                EmptyState(Icons.Outlined.VideoLibrary, "No takes yet", "Upload a video from this phone, or let an agent register its render.") {
                    Button(onClick = { picker.launch("video/*") }, colors = accentButton(), shape = Corner) { Text("Upload a video") }
                }
            }
        } else if (s.mode == RoomMode.COMPARE && playable.size >= 2) {
            item(key = "compare") { CompareRoom(store, s, playable) }
        } else {
            item(key = "stage") { Stage(store, s) }
            s.activeTake?.let { t ->
                item(key = "active") { ActiveTakeInfo(t, onStar = { store.toggleStar(t) }, onMore = { takeSheet = t }) }
            }
        }

        s.upload?.let { u -> item(key = "upload") { UploadCard(u, onClose = { store.dismissUpload() }) } }

        if (p.takes.isNotEmpty()) {
            item(key = "versions-h") {
                Row(Modifier.fillMaxWidth().padding(start = 18.dp, end = 8.dp, top = 18.dp, bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                    SectionLabel("Versions (${p.takes.size})", Modifier.weight(1f))
                    TextButton(onClick = { picker.launch("video/*") }, enabled = s.upload?.let { it.done || it.error != null } ?: true) {
                        Icon(Icons.Filled.Add, null, tint = Rw.accent, modifier = Modifier.size(18.dp)); Text(" Add take", color = Rw.accent)
                    }
                }
            }
            items(p.takes, key = { it.id }) { t ->
                TakeRow(
                    t, active = s.mode == RoomMode.WATCH && t.id == s.activeTake?.id,
                    onClick = { if (s.mode == RoomMode.COMPARE) store.setMode(RoomMode.WATCH); store.selectTake(t.id) },
                    onMore = { takeSheet = t },
                )
            }
        }
    }

    takeSheet?.let { t ->
        ModalBottomSheet(onDismissRequest = { takeSheet = null }, containerColor = Rw.panel) {
            Column(Modifier.padding(horizontal = 18.dp).padding(bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(t.title, style = MaterialTheme.typography.titleMedium)
                Text("${Fmt.host(t.host)}: ${t.path}", style = MaterialTheme.typography.bodySmall.copy(fontFamily = FontFamily.Monospace), color = Rw.dim, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Spacer(Modifier.height(8.dp))
                SheetAction(if (t.starred) Icons.Filled.StarBorder else Icons.Filled.Star, if (t.starred) "Unstar" else "Star as a keeper") { takeSheet = null; store.toggleStar(t) }
                SheetAction(Icons.Filled.Edit, "Rename and notes") { takeSheet = null; editTake = t }
                SheetAction(Icons.Filled.ContentCopy, "Copy path") { takeSheet = null; copy(ctx, "Path", t.path); store.toast("Path copied") }
                SheetAction(Icons.Filled.Delete, "Move to trash", Rw.bad) { takeSheet = null; deleteTake = t }
            }
        }
    }
    editTake?.let { t ->
        TwoFieldDialog("Edit take", "Label", "Notes", t.label, t.notes, requireFirst = false, onDismiss = { editTake = null }) { l, n, _ -> store.editTake(t, l, n) }
    }
    deleteTake?.let { t ->
        ConfirmDialog("Move ${t.title} to the trash?", "The file itself stays where it is. You can undo this right after.", "Move to trash", onDismiss = { deleteTake = null }) { store.deleteTake(t) }
    }
    picked?.let { uri ->
        TwoFieldDialog(
            "Add a take", "Label", "Notes", first0 = "From phone",
            confirm = "Upload", requireFirst = false, onDismiss = { picked = null },
        ) { l, n, _ -> store.startUpload(uri, l, n) }
    }
    if (edit) {
        TwoFieldDialog("Edit project", "Title", "Description", p.title, p.description, thirdLabel = "Tags", third0 = p.tags.joinToString(", "), onDismiss = { edit = false }) { t, d, tags ->
            store.editProject(t, d, tags)
        }
    }
    if (colls) ProjectCollectionsDialog(s.collections, p.collections, onDismiss = { colls = false }) { store.setProjectCollections(it) }
    if (delete) {
        ConfirmDialog(
            "Delete ${p.title}?",
            "Its ${Fmt.plural(p.takes.size, "take")} leave Reelwell. Files on the PC or Mac stay where they are; uploaded copies are removed.",
            "Delete", onDismiss = { delete = false },
        ) { store.deleteProject() }
    }
}

@Composable
private fun SheetAction(icon: androidx.compose.ui.graphics.vector.ImageVector, text: String, color: Color = Rw.text, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clip(SmallCorner).clickable(onClick = onClick).padding(vertical = 13.dp, horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(icon, null, tint = if (color == Rw.text) Rw.soft else color, modifier = Modifier.size(20.dp))
        Spacer(Modifier.width(14.dp))
        Text(text, color = color, style = MaterialTheme.typography.bodyLarge)
    }
}

@Composable
private fun Stage(store: Store, s: UiState) {
    val t = s.activeTake ?: return
    // Tall (phone-shot) takes get a capped height so the versions list stays in reach.
    BoxWithConstraints(Modifier.fillMaxWidth().padding(horizontal = 14.dp)) {
        val ratio = t.aspect.coerceIn(0.5f, 2.4f)
        val h = (maxWidth / ratio).coerceAtMost(maxWidth * 1.1f)
        Box(Modifier.fillMaxWidth().height(h).clip(Corner).background(Rw.black)) {
            if (t.playable) {
                val player = remember(store.api) { store.ensureMainPlayer() }
                VideoView(player, Modifier.fillMaxSize(), onFullscreen = { store.setFullscreen(it) })
            } else {
                Poster(t.posterUrl, Modifier.fillMaxSize())
                Column(
                    Modifier.align(Alignment.Center).padding(20.dp).clip(Corner).background(Color(0xE6151A1D)).border(1.dp, Rw.line, Corner).padding(16.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp), horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    Icon(Icons.Outlined.Laptop, null, tint = Rw.warn)
                    Text(if (t.availability == "mac_only") "This take lives on the Mac" else "The file isn't on the server", style = MaterialTheme.typography.titleSmall)
                    Text(
                        if (t.availability == "mac_only") "Only takes stored on the server stream to this phone. Copy the file to the server and register it there." else "It was moved or deleted on ${Fmt.host(t.host)}.",
                        color = Rw.dim, style = MaterialTheme.typography.bodySmall,
                    )
                }
            }
        }
    }
}

@Composable
private fun ActiveTakeInfo(t: Take, onStar: () -> Unit, onMore: () -> Unit) {
    Column(Modifier.padding(start = 18.dp, end = 6.dp, top = 12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(t.title, style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f), maxLines = 2, overflow = TextOverflow.Ellipsis)
            IconButton(onClick = onStar) { Icon(if (t.starred) Icons.Filled.Star else Icons.Filled.StarBorder, "Star", tint = if (t.starred) Rw.warn else Rw.dim) }
            IconButton(onClick = onMore) { Icon(Icons.Filled.MoreVert, "Take actions", tint = Rw.dim) }
        }
        MetaRow(t)
        val extra = listOfNotNull(
            Fmt.size(t.size).ifBlank { null },
            t.codec.ifBlank { null }?.uppercase(),
            t.sourceTool.ifBlank { null },
            Fmt.ago(t.created).ifBlank { null },
        ).joinToString(" · ")
        if (extra.isNotBlank()) Text(extra, color = Rw.dim, style = MaterialTheme.typography.bodySmall)
        if (t.notes.isNotBlank()) Text(t.notes, color = Rw.soft, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(end = 12.dp, top = 2.dp))
    }
}

@kotlin.OptIn(ExperimentalFoundationApi::class)
@Composable
private fun TakeRow(t: Take, active: Boolean, onClick: () -> Unit, onMore: () -> Unit) {
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 4.dp).clip(Corner)
            .background(if (active) Color(0xFF13241F) else Rw.panel)
            .border(1.dp, if (active) Color(0xFF1F5A4A) else Rw.line, Corner)
            .combinedClickable(onClick = onClick, onLongClick = onMore)
            .padding(8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.width(112.dp).aspectRatio(16f / 9f).clip(SmallCorner)) {
            Poster(t.posterUrl, Modifier.fillMaxSize(), label = "v${t.versionNum}")
            if (t.duration > 0) Text(
                Fmt.duration(t.duration), style = MaterialTheme.typography.labelSmall.copy(fontFamily = FontFamily.Monospace), color = Rw.text,
                modifier = Modifier.align(Alignment.BottomEnd).padding(4.dp).clip(SmallCorner).background(Color(0xCC0E1113)).padding(horizontal = 4.dp, vertical = 1.dp),
            )
        }
        Column(Modifier.weight(1f).padding(start = 12.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(t.title, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f, fill = false))
                if (t.starred) { Spacer(Modifier.width(4.dp)); Icon(Icons.Filled.Star, "Starred", tint = Rw.warn, modifier = Modifier.size(15.dp)) }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                HostBadge(t)
                Text(Fmt.ago(t.created), style = MaterialTheme.typography.bodySmall, color = Rw.dim, maxLines = 1)
            }
            if (t.notes.isNotBlank()) Text(t.notes, style = MaterialTheme.typography.bodySmall, color = Rw.dim, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        IconButton(onClick = onMore) { Icon(Icons.Filled.MoreVert, "Take actions", tint = Rw.dim) }
    }
}

@Composable
private fun UploadCard(u: Upload, onClose: () -> Unit) {
    Panel(Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 10.dp)) {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Outlined.CloudUpload, null, tint = if (u.error != null) Rw.bad else Rw.accent)
                Spacer(Modifier.width(10.dp))
                Column(Modifier.weight(1f)) {
                    Text(
                        when { u.error != null -> "Upload failed"; u.done -> "Uploaded"; u.progress >= 1f -> "Making a poster…"; else -> "Uploading ${(u.progress * 100).toInt()}%" },
                        style = MaterialTheme.typography.titleSmall,
                    )
                    Text(u.error ?: "${u.label} → ${u.project}", color = if (u.error != null) Rw.bad else Rw.dim, style = MaterialTheme.typography.bodySmall, maxLines = 2)
                }
                if (u.done || u.error != null) TextButton(onClick = onClose) { Text("OK", color = Rw.soft) }
            }
            if (u.error == null && !u.done) {
                if (u.progress >= 1f) LinearProgressIndicator(Modifier.fillMaxWidth(), color = Rw.accent, trackColor = Rw.line)
                else LinearProgressIndicator(progress = { u.progress }, modifier = Modifier.fillMaxWidth(), color = Rw.accent, trackColor = Rw.line)
            }
        }
    }
}

// ------------------------------------------------------------------ compare

@Composable
private fun CompareRoom(store: Store, s: UiState, playable: List<Take>) {
    val pair = remember(store.api) { store.ensureComparePlayers() } ?: return
    var pos by remember { mutableLongStateOf(0L) }
    var dur by remember { mutableLongStateOf(0L) }
    var playing by remember { mutableStateOf(false) }
    var dragging by remember { mutableStateOf(false) }
    var dragAt by remember { mutableFloatStateOf(0f) }
    LaunchedEffect(pair) {
        while (true) {
            val (a, b) = pair
            if (!dragging) pos = a.currentPosition
            dur = maxOf(a.duration, b.duration, 0L)
            playing = a.isPlaying || b.isPlaying
            delay(200)
        }
    }
    val ids = s.compareIds
    Column(Modifier.padding(horizontal = 14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        listOf(0, 1).forEach { slot ->
            val t = playable.firstOrNull { it.id == ids.getOrNull(slot) }
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(if (slot == 0) "A" else "B", style = MaterialTheme.typography.titleSmall, color = Rw.accentInk,
                        modifier = Modifier.clip(SmallCorner).background(Rw.accent).padding(horizontal = 7.dp, vertical = 1.dp))
                    Spacer(Modifier.width(8.dp))
                    LazyRow(Modifier.weight(1f), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        items(playable, key = { it.id }) { o -> Pill("v${o.versionNum}", o.id == t?.id, { store.setCompareSlot(slot, o.id) }) }
                    }
                    IconButton(onClick = { store.setCompareSound(slot) }) {
                        Icon(
                            if (s.compareSoundFrom == slot) Icons.AutoMirrored.Filled.VolumeUp else Icons.AutoMirrored.Filled.VolumeOff,
                            "Sound from ${if (slot == 0) "A" else "B"}", tint = if (s.compareSoundFrom == slot) Rw.accent else Rw.dim,
                        )
                    }
                }
                Box(Modifier.fillMaxWidth().aspectRatio((t?.aspect ?: (16f / 9f)).coerceIn(1f, 2.4f)).clip(Corner).background(Rw.black)) {
                    VideoView(if (slot == 0) pair.first else pair.second, Modifier.fillMaxSize(), controls = false)
                    if (t != null) Text(
                        t.title, style = MaterialTheme.typography.labelMedium, color = Rw.text, maxLines = 1, overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.align(Alignment.TopStart).padding(8.dp).clip(SmallCorner).background(Color(0xB30E1113)).padding(horizontal = 7.dp, vertical = 3.dp),
                    )
                }
            }
        }
        Panel(Modifier.fillMaxWidth(), padding = 10.dp) {
            Column {
                Slider(
                    value = if (dragging) dragAt else if (dur > 0) pos.toFloat() / dur else 0f,
                    onValueChange = { dragging = true; dragAt = it },
                    onValueChangeFinished = { store.compareSeek((dragAt * dur).toLong()); pos = (dragAt * dur).toLong(); dragging = false },
                    colors = SliderDefaults.colors(thumbColor = Rw.accent, activeTrackColor = Rw.accent, inactiveTrackColor = Rw.line),
                )
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        "${Fmt.millis(if (dragging) (dragAt * dur).toLong() else pos)} / ${Fmt.millis(dur)}",
                        style = MaterialTheme.typography.bodySmall.copy(fontFamily = FontFamily.Monospace), color = Rw.soft, modifier = Modifier.weight(1f).padding(start = 6.dp),
                    )
                    IconButton(onClick = { store.compareStep(-5000) }) { Icon(Icons.Filled.Replay5, "Back 5 s", tint = Rw.soft) }
                    FilledIconButton(
                        onClick = { store.comparePlayPause() },
                        colors = IconButtonDefaults.filledIconButtonColors(containerColor = Rw.accent, contentColor = Rw.accentInk),
                        modifier = Modifier.size(46.dp),
                    ) { Icon(if (playing) Icons.Filled.Pause else Icons.Filled.PlayArrow, if (playing) "Pause both" else "Play both") }
                    IconButton(onClick = { store.compareStep(5000) }) { Icon(Icons.Filled.Forward5, "Forward 5 s", tint = Rw.soft) }
                }
                Text("Both cuts play on one clock. The speaker icon picks whose sound you hear.", color = Rw.dim, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(start = 6.dp, top = 2.dp))
            }
        }
    }
}
