package com.openvibes.reelwell

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ModelsTest {
    private val projectJson = """
        {"project":{"id":"p1","slug":"harbor-lights","title":"Harbor Lights","description":"Launch film",
         "tags":["launch","remotion"],"pinned":true,"created":1.0,"updated":2.0,"take_count":2,"hosts":["mac","server"],
         "collections":[{"id":"c1","slug":"launch-films","title":"Launch films"}],
         "takes":[
          {"id":"t2","project_id":"p1","version_num":2,"label":"Tighter intro","host":"server","path":"harbor_v2.mp4",
           "duration":10.0,"width":1280,"height":720,"fps":30.0,"size":3566716,"codec":"h264","notes":"",
           "source_tool":"upload","starred":true,"created":5.0,"playable":true,"availability":"playable",
           "stream_url":"/api/v1/takes/t2/stream","poster_url":"/api/v1/takes/t2/poster"},
          {"id":"t1","project_id":"p1","version_num":1,"label":"","host":"mac","path":"/Users/sam/x.mov",
           "duration":0,"width":0,"height":0,"fps":0,"size":0,"codec":"","notes":"n","source_tool":"",
           "starred":false,"created":4.0,"playable":false,"availability":"mac_only","stream_url":null,"poster_url":null}
         ]}}
    """.trimIndent()

    @Test fun parsesProjectWithTakes() {
        val p = Parse.project(JSONObject(projectJson).getJSONObject("project"))
        assertEquals("harbor-lights", p.slug)
        assertEquals(listOf("launch", "remotion"), p.tags)
        assertTrue(p.pinned)
        assertEquals(2, p.takes.size)
        assertEquals("Launch films", p.collections.single().title)
        val (a, b) = p.takes
        assertEquals("v2 · Tighter intro", a.title)
        assertTrue(a.playable && a.starred)
        assertEquals("/api/v1/takes/t2/stream", a.streamUrl)
        assertEquals(16f / 9f, a.aspect, 0.001f)
        assertEquals("v1 · Untitled", b.title)
        assertFalse(b.playable)
        assertNull(b.streamUrl)
        assertNull(b.posterUrl)
        assertEquals("mac_only", b.availability)
        assertEquals(a, p.cover)
    }

    @Test fun parsesCollectionsAndKeys() {
        val c = Parse.collections(JSONObject("""{"collections":[{"id":"c","slug":"family","title":"Family","project_count":2,"take_count":3,"covers":["/a","/b"]}]}"""))
        assertEquals(2, c.single().projectCount)
        assertEquals(listOf("/a", "/b"), c.single().covers)
        val k = Parse.keys(JSONObject("""{"keys":[{"id":"k","name":"Mac","prefix":"rwk_abc","scope":"read","created":1.0,"last_used":null}]}"""))
        assertEquals("read", k.single().scope)
        assertNull(k.single().lastUsed)
    }

    @Test fun errorMessages() {
        assertEquals("Wrong email or password.", Parse.errorMessage("""{"error":{"code":"unauthorized","message":"Wrong email or password."}}""", 401))
        assertEquals("Field required", Parse.errorMessage("""{"detail":[{"msg":"Field required"}]}""", 422))
        assertEquals("Not found.", Parse.errorMessage("<html>", 404))
    }

    @Test fun serverUrls() {
        assertEquals("http://100.64.0.1:8880", Fmt.serverUrl(" 100.64.0.1:8880/app/ "))
        assertEquals("https://my-server:8880", Fmt.serverUrl("https://my-server:8880/"))
        assertEquals("", Fmt.serverUrl("  "))
    }

    @Test fun sessionCookie() {
        assertEquals("rws_abc", Fmt.sessionFromCookies(listOf("other=1; Path=/", "reelwell_session=rws_abc; HttpOnly; Max-Age=2592000; Path=/; SameSite=lax")))
        assertNull(Fmt.sessionFromCookies(listOf("other=1")))
    }

    @Test fun formatting() {
        assertEquals("0:09", Fmt.duration(9.0))
        assertEquals("1:02:05", Fmt.duration(3725.0))
        assertEquals("3.6 MB", Fmt.size(3_566_716))
        assertEquals("30 fps", Fmt.fps(30.0))
        assertEquals("29.97 fps", Fmt.fps(29.97))
        assertEquals("Mac", Fmt.host("mac"))
        assertEquals(listOf("launch", "remotion"), Fmt.tags("Launch, remotion launch"))
        assertEquals("just now", Fmt.ago(100.0, nowMs = 120_000))
        assertEquals("1 take", Fmt.plural(1, "take"))
    }
}
