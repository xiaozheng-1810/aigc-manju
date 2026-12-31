package com.huanmu.control.api;

/** P2：认证开启时越权/权限不足（映射为 HTTP 403）。继承 IllegalArgumentException 以兼容既有调用方。 */
public class AccessDeniedException extends IllegalArgumentException {
    public AccessDeniedException(String message) {
        super(message);
    }
}
