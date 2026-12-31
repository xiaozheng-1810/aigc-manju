package com.huanmu.control.api;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.huanmu.control.media.MediaService;
import org.springframework.web.bind.annotation.*;

import java.util.Map;

/** R4-6：POST /api/shots/{shotId}/identity-check（规格 #11）。 */
@RestController
@RequestMapping("/api/shots")
public class ShotController {

    private final MediaService media;
    private final AccessGuard access;
    private final ObjectMapper om = new ObjectMapper();

    public ShotController(MediaService media, AccessGuard access) {
        this.media = media;
        this.access = access;
    }

    @PostMapping("/{shotId}/identity-check")
    public Map<String, Object> identityCheck(@PathVariable long shotId,
                                             @RequestBody(required = false) Map<String, Object> body,
                                             jakarta.servlet.http.HttpServletRequest request) {
        access.requireShot(shotId, request);
        boolean multiFace = body != null && Boolean.TRUE.equals(body.get("multiFace"));
        return ApiResponse.ok(om.convertValue(media.checkShot(shotId, multiFace), Map.class));
    }

    /** P8/P9：画面文字（OCR）+ 语音校对（ASR）质量门。 */
    @PostMapping("/{shotId}/quality-check")
    public Map<String, Object> qualityCheck(@PathVariable long shotId, jakarta.servlet.http.HttpServletRequest request) {
        access.requireShot(shotId, request);
        return ApiResponse.ok(om.convertValue(media.qualityCheck(shotId), Map.class));
    }
}