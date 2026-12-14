package com.openvibes.reelwell

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.GridItemSpan
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Key
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.PushPin
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.outlined.Collections
import androidx.compose.material.icons.outlined.History
import androidx.compose.material.icons.outlined.VideoLibrary
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp

// ------------------------------------------------------------------ shared bits

@Composable
fun TopTitle(title: String, sub: String? = null, onBack: (() -> Unit)? = null, actions: @Composable () -> Unit = {}) {
    Row(
        Modifier.fillMaxWidth().statusBarsPadding().padding(start = if (onBack != null) 4.dp else 18.dp, end = 6.dp, top = 8.dp, bottom = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (onBack != null) IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") }
        Column(Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.headlineSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (sub != null) Text(sub, style = MaterialTheme.typography.bodySmall, color = Rw.dim, maxLines = 1)
        }
        actions()
    }
}

@Composable
fun ProjectCard(p: Project, onClick: () -> Unit) {
    val cover = p.cover
    Column(
        Modifier.clip(Corner).background(Rw.panel).border(1.dp, Rw.line, Corner).clickable(onClick = onClick)
    ) {
        Box(Modifier.fillMaxWidth().aspectRatio(16f / 9f)) {
            Poster(cover?.posterUrl, Modifier.fillMaxSize())
            Row(Modifier.align(Alignment.TopStart).padding(6.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                if (p.pinned) {
                    Box(Modifier.clip(SmallCorner).background(Color(0xCC0E1113)).padding(3.dp)) {
                        Icon(Icons.Filled.PushPin, "Pinned", tint = Rw.warn, modifier = Modifier.size(13.dp))
                    }
                }
            }
            Text(
                Fmt.plural(p.takeCount, "take"),
                style = MaterialTheme.typography.labelSmall,
                color = Rw.text,
                modifier = Modifier.align(Alignment.BottomEnd).padding(6.dp).clip(SmallCorner).background(Color(0xCC0E1113)).padding(horizontal = 6.dp, vertical = 2.dp),
            )
        }
        Column(Modifier.padding(horizontal = 10.dp, vertical = 9.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Text(p.title, style = MaterialTheme.typography.titleSmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(
                listOfNotNull(p.latest?.label?.ifBlank { null }, Fmt.ago(p.updated)).joinToString(" · "),
                style = MaterialTheme.typography.bodySmall, color = Rw.dim, maxLines = 1, overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

// ------------------------------------------------------------------ projects

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ProjectsScreen(store: Store, s: UiState) {
    var newProject by remember { mutableStateOf(false) }
    LaunchedEffect(s.pendingOpen) { if (s.pendingOpen == "new-project") { newProject = true; store.consumePendingOpen() } }
    Box(Modifier.fillMaxSize()) {
        PullToRefreshBox(isRefreshing = s.loadingProjects && s.projectsLoaded, onRefresh = { store.refreshProjects(); store.refreshCollections() }) {
            LazyVerticalGrid(
                columns = GridCells.Adaptive(160.dp),
                contentPadding = PaddingValues(start = 14.dp, end = 14.dp, bottom = 96.dp),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
                modifier = Modifier.fillMaxSize(),
            ) {
                item(span = { GridItemSpan(maxLineSpan) }) {
                    Column(Modifier.statusBarsPadding().padding(top = 10.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Image(painterResource(R.drawable.ic_launcher_foreground), null, Modifier.size(34.dp).clip(RoundedCornerShape(8.dp)).background(Rw.bg))
                            Spacer(Modifier.width(8.dp))
                            Text("Reelwell", style = MaterialTheme.typography.headlineSmall, modifier = Modifier.weight(1f))
                        }
                        SearchField(s.query) { store.setQuery(it) }
                        if (s.collections.isNotEmpty()) {
                            LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                item { Pill("All", s.filter.isEmpty(), { if (s.filter.isNotEmpty()) store.setFilter(s.filter) }) }
                                items(s.collections, key = { it.id }) { c -> Pill(c.title, s.filter == c.slug, { store.setFilter(c.slug) }) }
                            }
                        }
                        Spacer(Modifier.height(2.dp))
                    }
                }
                if (s.projectsLoaded && s.projects.isEmpty()) {
                    item(span = { GridItemSpan(maxLineSpan) }) {
                        if (s.query.isNotBlank() || s.filter.isNotBlank()) EmptyState(Icons.Filled.Search, "Nothing matches", "Try other words, or show all collections.")
                        else EmptyState(Icons.Outlined.VideoLibrary, "No films yet", "Make a project, then upload a video from this phone. Agents add their renders over MCP.")
                    }
                }
                items(s.projects, key = { it.id }) { p -> ProjectCard(p) { store.openProject(p.slug) } }
            }
        }
        ExtendedFloatingActionButton(
            onClick = { newProject = true },
            containerColor = Rw.accent, contentColor = Rw.accentInk,
            icon = { Icon(Icons.Filled.Add, null) }, text = { Text("New project") },
            modifier = Modifier.align(Alignment.BottomEnd).padding(16.dp),
        )
    }
    if (newProject) {
        TwoFieldDialog(
            title = "New project", firstLabel = "Title", secondLabel = "Description", thirdLabel = "Tags", confirm = "Create",
            onDismiss = { newProject = false },
        ) { t, d, tags -> store.createProject(t, d, tags) }
    }
}

@Composable
private fun SearchField(q: String, onChange: (String) -> Unit) {
    Row(
        Modifier.fillMaxWidth().clip(Corner).background(Color(0xFF0B0E10)).border(1.dp, Rw.line, Corner).padding(horizontal = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(Icons.Filled.Search, null, tint = Rw.dim, modifier = Modifier.size(20.dp))
        androidx.compose.foundation.text.BasicTextField(
            value = q, onValueChange = onChange, singleLine = true,
            textStyle = MaterialTheme.typography.bodyLarge.copy(color = Rw.text),
            cursorBrush = androidx.compose.ui.graphics.SolidColor(Rw.accent),
            modifier = Modifier.weight(1f).padding(horizontal = 10.dp, vertical = 13.dp),
            decorationBox = { inner ->
                if (q.isEmpty()) Text("Search titles, notes, paths", color = Rw.line2, style = MaterialTheme.typography.bodyLarge)
                inner()
            },
        )
        if (q.isNotEmpty()) IconButton(onClick = { onChange("") }, modifier = Modifier.size(32.dp)) { Icon(Icons.Filled.Close, "Clear", tint = Rw.dim) }
    }
}

// ------------------------------------------------------------------ collections

@Composable
private fun Mosaic(covers: List<String>, modifier: Modifier) {
    Box(modifier.background(Rw.panel2)) {
        when (covers.size) {
            0 -> Poster(null, Modifier.fillMaxSize())
            1 -> Poster(covers[0], Modifier.fillMaxSize())
            else -> Row(Modifier.fillMaxSize(), horizontalArrangement = Arrangement.spacedBy(2.dp)) {
                Poster(covers[0], Modifier.weight(1f).fillMaxSize())
                Column(Modifier.weight(1f).fillMaxSize(), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Poster(covers[1], Modifier.weight(1f).fillMaxWidth())
                    if (covers.size > 2) Poster(covers[2], Modifier.weight(1f).fillMaxWidth())
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CollectionsScreen(store: Store, s: UiState) {
    var create by remember { mutableStateOf(false) }
    LaunchedEffect(s.pendingOpen) { if (s.pendingOpen == "new-collection") { create = true; store.consumePendingOpen() } }
    Box(Modifier.fillMaxSize()) {
        PullToRefreshBox(isRefreshing = s.loadingCollections && s.collectionsLoaded, onRefresh = { store.refreshCollections() }) {
            LazyColumn(contentPadding = PaddingValues(start = 14.dp, end = 14.dp, bottom = 96.dp), verticalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxSize()) {
                item { TopTitle("Collections", "Projects grouped by theme. A project can sit in several.") }
                if (s.collectionsLoaded && s.collections.isEmpty()) {
                    item { EmptyState(Icons.Outlined.Collections, "No collections yet", "Group projects: launch films, Blender, family videos…") }
                }
                items(s.collections, key = { it.id }) { c ->
                    Row(
                        Modifier.fillMaxWidth().clip(Corner).background(Rw.panel).border(1.dp, Rw.line, Corner).clickable { store.openCollection(c.slug) }.padding(10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Mosaic(c.covers, Modifier.width(132.dp).aspectRatio(16f / 9f).clip(SmallCorner))
                        Column(Modifier.weight(1f).padding(start = 12.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                            Text(c.title, style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            Text("${Fmt.plural(c.projectCount, "project")} · ${Fmt.plural(c.takeCount, "take")}", style = MaterialTheme.typography.bodySmall, color = Rw.dim)
                            if (c.description.isNotBlank()) Text(c.description, style = MaterialTheme.typography.bodySmall, color = Rw.soft, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        }
                    }
                }
            }
        }
        ExtendedFloatingActionButton(
            onClick = { create = true }, containerColor = Rw.accent, contentColor = Rw.accentInk,
            icon = { Icon(Icons.Filled.Add, null) }, text = { Text("New collection") },
            modifier = Modifier.align(Alignment.BottomEnd).padding(16.dp),
        )
    }
    if (create) {
        TwoFieldDialog("New collection", "Title", "Description", confirm = "Create", onDismiss = { create = false }) { t, d, _ -> store.createCollection(t, d) }
    }
}

@Composable
fun CollectionPage(store: Store, s: UiState) {
    val c = s.openCollection
    var menu by remember { mutableStateOf(false) }
    var edit by remember { mutableStateOf(false) }
    var delete by remember { mutableStateOf(false) }
    LazyVerticalGrid(
        columns = GridCells.Adaptive(160.dp),
        contentPadding = PaddingValues(start = 14.dp, end = 14.dp, bottom = 32.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
        modifier = Modifier.fillMaxSize(),
    ) {
        item(span = { GridItemSpan(maxLineSpan) }) {
            Column {
                TopTitle(c?.title ?: "Collection", c?.let { "${Fmt.plural(it.projectCount, "project")} · ${Fmt.plural(it.takeCount, "take")}" }, onBack = { store.back() }) {
                    if (c != null) Box {
                        IconButton(onClick = { menu = true }) { Icon(Icons.Filled.MoreVert, "More") }
                        DropdownMenu(menu, { menu = false }, containerColor = Rw.panel2) {
                            DropdownMenuItem(text = { Text("Edit") }, leadingIcon = { Icon(Icons.Filled.Edit, null) }, onClick = { menu = false; edit = true })
                            DropdownMenuItem(text = { Text("Delete collection", color = Rw.bad) }, leadingIcon = { Icon(Icons.Filled.Delete, null, tint = Rw.bad) }, onClick = { menu = false; delete = true })
                        }
                    }
                }
                if (!c?.description.isNullOrBlank()) Text(c!!.description, color = Rw.soft, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(horizontal = 4.dp, vertical = 4.dp))
                Spacer(Modifier.height(6.dp))
            }
        }
        if (c != null && c.projects.isEmpty()) {
            item(span = { GridItemSpan(maxLineSpan) }) {
                EmptyState(Icons.Outlined.Collections, "Empty collection", "Open a project and add it here with its ⋮ menu → Collections.")
            }
        }
        items(c?.projects.orEmpty(), key = { it.id }) { p -> ProjectCard(p) { store.openProject(p.slug) } }
    }
    if (edit && c != null) TwoFieldDialog("Edit collection", "Title", "Description", c.title, c.description, onDismiss = { edit = false }) { t, d, _ -> store.editCollection(t, d) }
    if (delete && c != null) ConfirmDialog("Delete ${c.title}?", "Only the collection goes. Its projects and takes stay in Projects.", "Delete", onDismiss = { delete = false }) { store.deleteCollection() }
}

/** Pick which collections the open project belongs to; a typed name makes a new one. */
@Composable
fun ProjectCollectionsDialog(all: List<Collection>, current: List<CollectionRef>, onDismiss: () -> Unit, onSave: (List<String>) -> Unit) {
    var picked by remember { mutableStateOf(current.map { it.id }.toSet()) }
    var newName by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = Rw.panel,
        title = { Text("Collections") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                if (all.isEmpty()) Text("No collections yet. Name one below.", color = Rw.dim, style = MaterialTheme.typography.bodySmall)
                all.forEach { c ->
                    Row(
                        Modifier.fillMaxWidth().clip(SmallCorner).clickable { picked = if (c.id in picked) picked - c.id else picked + c.id },
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Checkbox(c.id in picked, { picked = if (it) picked + c.id else picked - c.id }, colors = CheckboxDefaults.colors(checkedColor = Rw.accent, checkmarkColor = Rw.accentInk))
                        Text(c.title, modifier = Modifier.weight(1f))
                        Text("${c.projectCount}", color = Rw.dim, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(end = 8.dp))
                    }
                }
                Spacer(Modifier.height(8.dp))
                Field(newName, { newName = it }, "New collection", placeholder = "e.g. Blender")
            }
        },
        confirmButton = {
            TextButton(onClick = {
                onSave(picked.toList() + listOfNotNull(newName.trim().ifBlank { null }))
                onDismiss()
            }) { Text("Save", color = Rw.accent) }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel", color = Rw.soft) } },
    )
}

// ------------------------------------------------------------------ activity

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ActivityScreen(store: Store, s: UiState) {
    val groups = s.activity.groupBy { Fmt.dayLabel(it.at) }
    PullToRefreshBox(isRefreshing = s.loadingActivity && s.activity.isNotEmpty(), onRefresh = { store.refreshActivity() }) {
        LazyColumn(contentPadding = PaddingValues(start = 14.dp, end = 14.dp, bottom = 24.dp), modifier = Modifier.fillMaxSize()) {
            item { TopTitle("Activity", "What you, the web app and agents changed") }
            if (!s.loadingActivity && s.activity.isEmpty()) item { EmptyState(Icons.Outlined.History, "Nothing yet", "Changes from every app and agent show up here.") }
            groups.forEach { (day, rows) ->
                item(key = "h-$day") { SectionLabel(day, Modifier.padding(start = 4.dp, top = 16.dp, bottom = 8.dp)) }
                item(key = "g-$day") {
                    Column(Modifier.clip(Corner).background(Rw.panel).border(1.dp, Rw.line, Corner)) {
                        rows.forEachIndexed { i, a ->
                            if (i > 0) HorizontalDivider(color = Rw.line)
                            Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 10.dp), verticalAlignment = Alignment.Top) {
                                Text(Fmt.clock(a.at), style = MaterialTheme.typography.bodySmall.copy(fontFamily = FontFamily.Monospace), color = Rw.dim, modifier = Modifier.width(48.dp).padding(top = 1.dp))
                                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                    Text(buildString { append(a.action); if (a.target.isNotBlank()) append(" · ").append(a.target) }, style = MaterialTheme.typography.bodyMedium)
                                    if (a.detail.isNotBlank()) Text(a.detail, style = MaterialTheme.typography.bodySmall, color = Rw.dim, maxLines = 2, overflow = TextOverflow.Ellipsis)
                                }
                                Spacer(Modifier.width(8.dp))
                                Badge(if (a.via == "api") "agent" else a.via, color = if (a.via == "api") Rw.warn else Rw.soft)
                            }
                        }
                    }
                }
            }
        }
    }
}

// ------------------------------------------------------------------ you

@Composable
fun YouScreen(store: Store, s: UiState) {
    val ctx = LocalContext.current
    var newKey by remember { mutableStateOf(false) }
    var revoke by remember { mutableStateOf<ApiKey?>(null) }
    var signOut by remember { mutableStateOf(false) }
    LazyColumn(contentPadding = PaddingValues(start = 14.dp, end = 14.dp, bottom = 24.dp), verticalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxSize()) {
        item { TopTitle("You") }
        item {
            Panel(Modifier.fillMaxWidth()) {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(s.user?.name.orEmpty(), style = MaterialTheme.typography.titleMedium)
                    Text(s.user?.email.orEmpty(), color = Rw.soft, style = MaterialTheme.typography.bodyMedium)
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.padding(top = 4.dp)) {
                        Badge(s.user?.role.orEmpty().replaceFirstChar { it.uppercase() })
                        Badge(s.serverUrl.removePrefix("http://").removePrefix("https://"), mono = true)
                    }
                }
            }
        }
        item {
            Row(Modifier.padding(top = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    SectionLabel("AI access")
                    Text("API keys (rwk_) let agents add their renders over MCP.", color = Rw.dim, style = MaterialTheme.typography.bodySmall)
                }
                TextButton(onClick = { newKey = true }) { Icon(Icons.Filled.Add, null, tint = Rw.accent); Text(" New key", color = Rw.accent) }
            }
        }
        if (s.keys.isEmpty()) item { Text("No keys yet.", color = Rw.dim, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(4.dp)) }
        items(s.keys, key = { it.id }) { k ->
            Row(
                Modifier.fillMaxWidth().clip(Corner).background(Rw.panel).border(1.dp, Rw.line, Corner).padding(start = 12.dp, top = 8.dp, bottom = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(Icons.Filled.Key, null, tint = Rw.dim, modifier = Modifier.size(18.dp))
                Column(Modifier.weight(1f).padding(start = 10.dp)) {
                    Text(k.name, style = MaterialTheme.typography.titleSmall)
                    Text(
                        "${k.prefix}… · ${if (k.scope == "read") "read-only" else "full"} · used ${k.lastUsed?.let { Fmt.ago(it) } ?: "never"}",
                        style = MaterialTheme.typography.bodySmall.copy(fontFamily = FontFamily.Monospace), color = Rw.dim,
                    )
                }
                IconButton(onClick = { revoke = k }) { Icon(Icons.Filled.Delete, "Revoke", tint = Rw.dim) }
            }
        }
        item {
            Column(Modifier.padding(top = 18.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedButton(onClick = { signOut = true }, shape = Corner, modifier = Modifier.fillMaxWidth()) { Text("Sign out", color = Rw.bad) }
                Text("Reelwell for Android ${BuildConfig.VERSION_NAME}", color = Rw.dim, style = MaterialTheme.typography.bodySmall, modifier = Modifier.align(Alignment.CenterHorizontally))
            }
        }
    }
    if (newKey) {
        var name by remember { mutableStateOf("") }
        var readOnly by remember { mutableStateOf(false) }
        AlertDialog(
            onDismissRequest = { newKey = false }, containerColor = Rw.panel,
            title = { Text("New API key") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Field(name, { name = it }, "Name", placeholder = "Claude Code on the Mac")
                    Row(Modifier.clickable { readOnly = !readOnly }, verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(readOnly, { readOnly = it }, colors = CheckboxDefaults.colors(checkedColor = Rw.accent, checkmarkColor = Rw.accentInk))
                        Text("Read-only")
                    }
                }
            },
            confirmButton = { TextButton(onClick = { store.createKey(name, readOnly); newKey = false }) { Text("Create", color = Rw.accent) } },
            dismissButton = { TextButton(onClick = { newKey = false }) { Text("Cancel", color = Rw.soft) } },
        )
    }
    s.newKey?.let { raw ->
        AlertDialog(
            onDismissRequest = { store.clearNewKey() }, containerColor = Rw.panel,
            title = { Text("Copy your key now") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("It won't be shown again.", color = Rw.soft)
                    Text(raw, style = MaterialTheme.typography.bodySmall.copy(fontFamily = FontFamily.Monospace), modifier = Modifier.clip(SmallCorner).background(Color(0xFF0B0E10)).padding(10.dp))
                }
            },
            confirmButton = {
                TextButton(onClick = { copy(ctx, "Reelwell key", raw); store.toast("Key copied"); store.clearNewKey() }) {
                    Icon(Icons.Filled.ContentCopy, null, tint = Rw.accent, modifier = Modifier.size(16.dp)); Text(" Copy", color = Rw.accent)
                }
            },
            dismissButton = { TextButton(onClick = { store.clearNewKey() }) { Text("Done", color = Rw.soft) } },
        )
    }
    revoke?.let { k -> ConfirmDialog("Revoke ${k.name}?", "Anything using this key loses access right away.", "Revoke", onDismiss = { revoke = null }) { store.deleteKey(k) } }
    if (signOut) ConfirmDialog("Sign out?", "You'll need your password to sign in again.", "Sign out", onDismiss = { signOut = false }) { store.signOut() }
}

fun copy(ctx: Context, label: String, text: String) {
    (ctx.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText(label, text))
}
