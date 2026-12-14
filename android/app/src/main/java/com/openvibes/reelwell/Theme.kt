package com.openvibes.reelwell

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp

/** Reelwell's palette, the same as the web app's style.css. */
object Rw {
    val bg = Color(0xFF0E1113)
    val panel = Color(0xFF151A1D)
    val panel2 = Color(0xFF1E2529)
    val line = Color(0xFF2A3339)
    val line2 = Color(0xFF3A464E)
    val text = Color(0xFFEEF3F5)
    val soft = Color(0xFFC5D0D6)
    val dim = Color(0xFF8D9DA6)
    val accent = Color(0xFF22D3A6)
    val accent2 = Color(0xFF4AE8BE)
    val accentInk = Color(0xFF07211B)
    val warn = Color(0xFFF5B841)
    val warnBg = Color(0xFF2C2311)
    val bad = Color(0xFFFF6B6B)
    val badBg = Color(0xFF31171A)
    val black = Color(0xFF000000)
}

private val scheme = darkColorScheme(
    primary = Rw.accent,
    onPrimary = Rw.accentInk,
    primaryContainer = Rw.accent,
    onPrimaryContainer = Rw.accentInk,
    secondary = Rw.warn,
    onSecondary = Color(0xFF241A04),
    background = Rw.bg,
    onBackground = Rw.text,
    surface = Rw.bg,
    onSurface = Rw.text,
    surfaceVariant = Rw.panel2,
    onSurfaceVariant = Rw.dim,
    surfaceContainerLowest = Rw.bg,
    surfaceContainerLow = Rw.panel,
    surfaceContainer = Rw.panel,
    surfaceContainerHigh = Rw.panel2,
    surfaceContainerHighest = Rw.panel2,
    outline = Rw.line2,
    outlineVariant = Rw.line,
    error = Rw.bad,
    onError = Color(0xFF2A0A0C),
    inverseSurface = Rw.text,
    inverseOnSurface = Rw.bg,
    inversePrimary = Color(0xFF0B7A5F),
    secondaryContainer = Color(0xFF173B33),
    onSecondaryContainer = Rw.accent2,
)

private val type = Typography(
    headlineMedium = TextStyle(fontSize = 26.sp, lineHeight = 32.sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.4).sp),
    headlineSmall = TextStyle(fontSize = 22.sp, lineHeight = 28.sp, fontWeight = FontWeight.Bold, letterSpacing = (-0.3).sp),
    titleLarge = TextStyle(fontSize = 19.sp, lineHeight = 24.sp, fontWeight = FontWeight.SemiBold, letterSpacing = (-0.2).sp),
    titleMedium = TextStyle(fontSize = 16.sp, lineHeight = 22.sp, fontWeight = FontWeight.SemiBold),
    titleSmall = TextStyle(fontSize = 14.sp, lineHeight = 20.sp, fontWeight = FontWeight.SemiBold),
    bodyLarge = TextStyle(fontSize = 16.sp, lineHeight = 23.sp),
    bodyMedium = TextStyle(fontSize = 14.sp, lineHeight = 20.sp),
    bodySmall = TextStyle(fontSize = 12.5.sp, lineHeight = 17.sp),
    labelLarge = TextStyle(fontSize = 14.sp, lineHeight = 20.sp, fontWeight = FontWeight.SemiBold),
    labelMedium = TextStyle(fontSize = 12.sp, lineHeight = 16.sp, fontWeight = FontWeight.Medium),
    labelSmall = TextStyle(fontSize = 11.sp, lineHeight = 14.sp, fontWeight = FontWeight.Medium),
)

@Composable
fun ReelwellTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = scheme, typography = type, content = content)
}
