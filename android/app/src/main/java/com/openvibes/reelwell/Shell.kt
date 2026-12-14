package com.openvibes.reelwell

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Collections
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.Person
import androidx.compose.material.icons.filled.VideoLibrary
import androidx.compose.material.icons.outlined.CloudOff
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarDuration
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.SnackbarResult
import androidx.compose.material3.Text
import androidx.compose.material3.Surface
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp

@Composable
fun App(store: Store, s: UiState) {
    CompositionLocalProvider(LocalImages provides store.images, LocalBase provides (store.api?.baseUrl ?: "")) {
      Surface(color = Rw.bg, contentColor = Rw.text, modifier = Modifier.fillMaxSize()) {
        when {
            s.booting && s.user == null -> Splash()
            s.token.isNotBlank() && s.user == null && s.bootError != null -> Offline(s, store)
            !s.signedIn -> SignIn(s, store)
            s.fullscreen && s.route is Route.ProjectPage -> FullscreenPlayer(store, s)
            else -> Main(store, s)
        }
      }
    }
}

@Composable
private fun Splash() {
    Box(Modifier.fillMaxSize().background(Rw.bg), contentAlignment = Alignment.Center) {
        CircularProgressIndicator(color = Rw.accent, strokeWidth = 3.dp)
    }
}

@Composable
private fun Offline(s: UiState, store: Store) {
    Box(Modifier.fillMaxSize().background(Rw.bg).safeDrawingPadding(), contentAlignment = Alignment.Center) {
        EmptyState(Icons.Outlined.CloudOff, "Can't reach your server", s.bootError ?: "") {
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                OutlinedButton(onClick = { store.signOut() }) { Text("Sign out", color = Rw.soft) }
                Button(onClick = { store.retry() }, colors = accentButton()) { Text("Try again") }
            }
        }
    }
}

@Composable
fun accentButton() = ButtonDefaults.buttonColors(containerColor = Rw.accent, contentColor = Rw.accentInk)

@Composable
private fun SignIn(s: UiState, store: Store) {
    var server by rememberSaveable { mutableStateOf(s.serverUrl) }
    var email by rememberSaveable { mutableStateOf("") }
    var password by rememberSaveable { mutableStateOf("") }
    var name by rememberSaveable { mutableStateOf("") }
    val firstAccount = s.status?.hasOwner == false
    val keyboard = LocalSoftwareKeyboardController.current
    val submit = { keyboard?.hide(); store.signIn(server, email, password, register = firstAccount, name = name) }
    LaunchedEffect(Unit) { if (server.isNotBlank() && s.status == null) store.checkServer(server) }

    Column(
        Modifier.fillMaxSize().background(Rw.bg).safeDrawingPadding().imePadding().verticalScroll(rememberScrollState()).padding(24.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Spacer(Modifier.height(36.dp))
        Image(painterResource(R.drawable.ic_launcher_foreground), null, modifier = Modifier.size(84.dp).clip(RoundedCornerShape(20.dp)).background(Rw.bg))
        Text("Reelwell", style = MaterialTheme.typography.headlineMedium)
        Text("Every cut, one room. Sign in to the Reelwell server on your tailnet.", color = Rw.dim, style = MaterialTheme.typography.bodyMedium)
        Spacer(Modifier.height(8.dp))
        Field(server, { server = it; if (s.status != null || s.signInError != null) store.serverEdited() }, "Server address", placeholder = "http://100.64.0.1:8880")
        if (s.status == null) {
            Button(
                onClick = { store.checkServer(server) },
                enabled = server.isNotBlank() && !s.signingIn,
                colors = accentButton(), shape = Corner, modifier = Modifier.fillMaxWidth().height(48.dp),
            ) { if (s.signingIn) CircularProgressIndicator(Modifier.size(18.dp), color = Rw.accentInk, strokeWidth = 2.dp) else Text("Continue") }
        } else {
            if (firstAccount) {
                Text("No account on this server yet. The first one becomes the owner.", color = Rw.warn, style = MaterialTheme.typography.bodySmall)
                Field(name, { name = it }, "Your name")
            }
            Field(email, { email = it }, "Email")
            OutlinedTextField(
                value = password, onValueChange = { password = it }, label = { Text("Password") }, singleLine = true,
                visualTransformation = PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
                keyboardActions = KeyboardActions(onDone = { submit() }),
                shape = Corner, modifier = Modifier.fillMaxWidth(),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedBorderColor = Rw.accent, unfocusedBorderColor = Rw.line, focusedLabelColor = Rw.accent, cursorColor = Rw.accent,
                    focusedContainerColor = Color(0xFF0B0E10), unfocusedContainerColor = Color(0xFF0B0E10),
                ),
            )
            Button(
                onClick = { submit() },
                enabled = !s.signingIn, colors = accentButton(), shape = Corner, modifier = Modifier.fillMaxWidth().height(48.dp),
            ) {
                if (s.signingIn) CircularProgressIndicator(Modifier.size(18.dp), color = Rw.accentInk, strokeWidth = 2.dp)
                else Text(if (firstAccount) "Create owner account" else "Sign in")
            }
        }
        s.signInError?.let { Text(it, color = Rw.bad, style = MaterialTheme.typography.bodySmall) }
        Spacer(Modifier.height(8.dp))
        Text(
            "Reelwell speaks plain HTTP. Keep the server on Tailscale or WireGuard, which encrypt the connection.",
            color = Rw.dim, style = MaterialTheme.typography.bodySmall,
        )
    }
}

@Composable
private fun Main(store: Store, s: UiState) {
    val snack = remember { SnackbarHostState() }
    LaunchedEffect(s.toast?.id) {
        val t = s.toast ?: return@LaunchedEffect
        val r = snack.showSnackbar(
            t.text,
            actionLabel = if (t.undoTakeId != null) "Undo" else null,
            duration = if (t.undoTakeId != null) SnackbarDuration.Long else SnackbarDuration.Short,
        )
        if (r == SnackbarResult.ActionPerformed && t.undoTakeId != null) store.undoDelete(t.undoTakeId)
        store.clearToast(t.id)
    }
    Scaffold(
        containerColor = Rw.bg,
        contentWindowInsets = WindowInsets(0),
        snackbarHost = { SnackbarHost(snack) },
        bottomBar = { if (s.route == null) BottomBar(s.tab) { store.selectTab(it) } },
    ) { pad ->
        Box(Modifier.fillMaxSize().padding(pad)) {
            when (val r = s.route) {
                is Route.ProjectPage -> ProjectRoom(store, s)
                is Route.CollectionPage -> CollectionPage(store, s)
                null -> when (s.tab) {
                    Tab.PROJECTS -> ProjectsScreen(store, s)
                    Tab.COLLECTIONS -> CollectionsScreen(store, s)
                    Tab.ACTIVITY -> ActivityScreen(store, s)
                    Tab.YOU -> YouScreen(store, s)
                }
            }
        }
    }
}

@Composable
private fun BottomBar(tab: Tab, onSelect: (Tab) -> Unit) {
    NavigationBar(containerColor = Rw.panel, tonalElevation = 0.dp) {
        val colors = NavigationBarItemDefaults.colors(
            selectedIconColor = Rw.accentInk, indicatorColor = Rw.accent,
            selectedTextColor = Rw.text, unselectedIconColor = Rw.dim, unselectedTextColor = Rw.dim,
        )
        listOf(
            Triple(Tab.PROJECTS, Icons.Filled.VideoLibrary, "Projects"),
            Triple(Tab.COLLECTIONS, Icons.Filled.Collections, "Collections"),
            Triple(Tab.ACTIVITY, Icons.Filled.History, "Activity"),
            Triple(Tab.YOU, Icons.Filled.Person, "You"),
        ).forEach { (t, icon, label) ->
            NavigationBarItem(selected = tab == t, onClick = { onSelect(t) }, icon = { Icon(icon, null) }, label = { Text(label) }, colors = colors)
        }
    }
}
