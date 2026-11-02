package com.fds.backoffice.controller;

import com.fds.backoffice.stream.SseEmitterRegistry;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.MediaType;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.io.IOException;
import java.util.Iterator;

@RestController
public class FraudStreamController {

    private static final Logger log = LoggerFactory.getLogger(FraudStreamController.class);
    private static final long SSE_TIMEOUT_MS = 5 * 60 * 1000L;

    private final SseEmitterRegistry emitterRegistry;

    public FraudStreamController(SseEmitterRegistry emitterRegistry) {
        this.emitterRegistry = emitterRegistry;
    }

    @GetMapping(value = "/api/stream/transactions", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    public SseEmitter streamTransactions() {
        SseEmitter emitter = new SseEmitter(SSE_TIMEOUT_MS);
        emitterRegistry.register(emitter);
        try {
            emitter.send(SseEmitter.event().name("connected").data("ok"));
        } catch (IOException e) {
            emitterRegistry.remove(emitter);
            emitter.completeWithError(e);
        }
        return emitter;
    }

    @KafkaListener(topics = "transactions-scored", groupId = "fds-dashboard")
    public void broadcastToClients(String message) {
        Iterator<SseEmitter> iterator = emitterRegistry.getEmitters().iterator();
        while (iterator.hasNext()) {
            SseEmitter emitter = iterator.next();
            try {
                emitter.send(SseEmitter.event().name("transaction").data(message));
            } catch (IOException e) {
                log.debug("Removing dead SSE emitter: {}", e.getMessage());
                emitterRegistry.remove(emitter);
                emitter.completeWithError(e);
            }
        }
    }
}
