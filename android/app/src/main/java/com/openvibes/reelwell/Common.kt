package com.openvibes.reelwell

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Movie
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.ImageLoader
import coil.compose.AsyncImage

val LocalImages = staticCompositionLocalOf<ImageLoader?> { null }
val LocalBase = staticCompositionLocalOf { "" }

val Corner = RoundedCornerShape(10.dp)
val SmallCorner = RoundedCornerShape(6.dp)

/** A take's poster (or a quiet placeholder with the version number). */
@Composable
fun Poster(url: String?, modifier: Modifier = Modifier, label: String? = null) {
    val loader = LocalImages.current
    val base = LocalBase.current
    Box(modifier.background(Rw.panel2), contentAlignment = Alignment.Center) {
        if (url != null && loader != null) {
            AsyncImage(
                model = if (url.startsWith("http")) url else base + url,
                imageLoader = loader,
                contentDescription = null,
                contentScale = ContentScale.Crop,
                modifier = Modifier.fillMaxSize(),
            )
        } else {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Icon(Icons.Outlined.Movie, null, tint = Rw.line2, modifier = Modifier.size(26.dp))
                if (label != null) Text(label, style = MaterialTheme.typography.labelSmall, color = Rw.dim)
            }
        }
    }
}

@Composable
fun Badge(text: String, color: Color = Rw.soft, bg: Color = Rw.panel2, border: Color = Rw.line, mono: Boolean = false) {
    Text(
        text,
        style = MaterialTheme.typography.labelSmall.copy(fontFamily = if (mono) FontFamily.Monospace else FontFamily.Default),
        color = color,
        maxLines = 1,
        modifier = Modifier.clip(SmallCorner).background(bg).border(1.dp, border, SmallCorner).padding(horizontal = 7.dp, vertical = 2.dp),
    )
}

@Composable
fun HostBadge(t: Take) {
    when (t.availability) {
        "playable" -> Badge(Fmt.host(t.host), color = Rw.accent2, bg = Color(0xFF0F2721), border = Color(0xFF1B4D40))
        "mac_only" -> Badge("On Mac", color = Rw.warn, bg = Rw.warnBg, border = Color(0xFF5A4517))
        else -> Badge("Missing", color = Rw.bad, bg = Rw.badBg, border = Color(0xFF63282E))
    }
}

@Composable
fun Pill(text: String, on: Boolean, onClick: () -> Unit, modifier: Modifier = Modifier) {
    Text(
        text,
        style = MaterialTheme.typography.labelLarge,
        color = if (on) Rw.accentInk else Rw.soft,
        maxLines = 1,
        overflow = TextOverflow.Ellipsis,
        modifier = modifier
            .clip(RoundedCornerShape(50))
            .background(if (on) Rw.accent else Rw.panel)
            .border(1.dp, if (on) Rw.accent else Rw.line, RoundedCornerShape(50))
            .clickable(onClick = onClick)
            .padding(horizontal = 14.dp, vertical = 7.dp),
    )
}

@Composable
fun Panel(modifier: Modifier = Modifier, padding: Dp = 14.dp, content: @Composable () -> Unit) {
    Box(
        modifier.clip(Corner).background(Rw.panel).border(1.dp, Rw.line, Corner).padding(padding)
    ) { content() }
}

@Composable
fun EmptyState(icon: ImageVector, title: String, text: String, action: (@Composable () -> Unit)? = null) {
    Column(
        Modifier.fillMaxWidth().padding(horizontal = 32.dp, vertical = 56.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Icon(icon, null, tint = Rw.line2, modifier = Modifier.size(40.dp))
        Text(title, style = MaterialTheme.typography.titleMedium, textAlign = TextAlign.Center)
        Text(text, style = MaterialTheme.typography.bodyMedium, color = Rw.dim, textAlign = TextAlign.Center)
        if (action != null) { Spacer(Modifier.height(6.dp)); action() }
    }
}

@Composable
fun SectionLabel(text: String, modifier: Modifier = Modifier) {
    Text(
        text.uppercase(),
        style = MaterialTheme.typography.labelSmall.copy(fontWeight = FontWeight.SemiBold, letterSpacing = 0.8.sp),
        color = Rw.dim,
        modifier = modifier,
    )
}

@Composable
fun Field(value: String, onChange: (String) -> Unit, label: String, modifier: Modifier = Modifier, singleLine: Boolean = true, minLines: Int = 1, placeholder: String? = null) {
    OutlinedTextField(
        value = value,
        onValueChange = onChange,
        label = { Text(label) },
        placeholder = placeholder?.let { { Text(it, color = Rw.line2) } },
        singleLine = singleLine,
        minLines = minLines,
        shape = Corner,
        colors = OutlinedTextFieldDefaults.colors(
            focusedBorderColor = Rw.accent,
            unfocusedBorderColor = Rw.line,
            focusedLabelColor = Rw.accent,
            cursorColor = Rw.accent,
            focusedContainerColor = Color(0xFF0B0E10),
            unfocusedContainerColor = Color(0xFF0B0E10),
        ),
        modifier = modifier.fillMaxWidth(),
    )
}

@Composable
fun ConfirmDialog(title: String, text: String, confirm: String, danger: Boolean = true, onDismiss: () -> Unit, onConfirm: () -> Unit) {
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = Rw.panel,
        title = { Text(title) },
        text = { Text(text, color = Rw.soft) },
        confirmButton = {
            TextButton(onClick = { onConfirm(); onDismiss() }) { Text(confirm, color = if (danger) Rw.bad else Rw.accent) }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel", color = Rw.soft) } },
    )
}

/** A dialog with a title field and a longer second field (projects, collections, takes). */
@Composable
fun TwoFieldDialog(
    title: String,
    firstLabel: String,
    secondLabel: String,
    first0: String = "",
    second0: String = "",
    thirdLabel: String? = null,
    third0: String = "",
    confirm: String = "Save",
    requireFirst: Boolean = true,
    onDismiss: () -> Unit,
    onSave: (String, String, String) -> Unit,
) {
    var a by remember { mutableStateOf(first0) }
    var b by remember { mutableStateOf(second0) }
    var c by remember { mutableStateOf(third0) }
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = Rw.panel,
        title = { Text(title) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Field(a, { a = it }, firstLabel)
                Field(b, { b = it }, secondLabel, singleLine = false, minLines = 2)
                if (thirdLabel != null) Field(c, { c = it }, thirdLabel, placeholder = "launch, remotion")
            }
        },
        confirmButton = {
            TextButton(enabled = !requireFirst || a.isNotBlank(), onClick = { onSave(a, b, c); onDismiss() }) { Text(confirm, color = Rw.accent) }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel", color = Rw.soft) } },
    )
}

@Composable
fun MetaRow(t: Take) {
    Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
        HostBadge(t)
        if (t.duration > 0) Badge(Fmt.duration(t.duration), mono = true)
        Fmt.resolution(t).takeIf { it.isNotEmpty() }?.let { Badge(it) }
        Fmt.fps(t.fps).takeIf { it.isNotEmpty() }?.let { Badge(it) }
    }
}
