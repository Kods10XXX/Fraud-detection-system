package com.fds.backoffice.kafka;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fds.backoffice.dto.ScoreResponse;
import com.fds.backoffice.dto.ScoredTransactionEvent;
import com.fds.backoffice.dto.TransactionDto;
import com.fds.backoffice.dto.TransactionRequest;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClientException;
import org.springframework.web.client.RestTemplate;

import java.util.Collections;
import java.util.List;

@Service
public class TransactionKafkaConsumer {

    private static final Logger log = LoggerFactory.getLogger(TransactionKafkaConsumer.class);
    private static final String TOPIC_SCORED = "transactions-scored";

    private final RestTemplate restTemplate;
    private final String scoringApiUrl;
    private final KafkaTemplate<String, String> kafkaTemplate;
    private final ObjectMapper objectMapper;

    public TransactionKafkaConsumer(
            RestTemplate scoringRestTemplate,
            @Value("${scoring.api.url}") String scoringApiUrl,
            KafkaTemplate<String, String> kafkaTemplate,
            ObjectMapper objectMapper) {
        this.restTemplate = scoringRestTemplate;
        this.scoringApiUrl = scoringApiUrl;
        this.kafkaTemplate = kafkaTemplate;
        this.objectMapper = objectMapper;
    }

    @KafkaListener(topics = "transactions-raw", groupId = "fds-backoffice")
    public void consumeRawTransaction(String message) {
        TransactionDto tx;
        try {
            tx = objectMapper.readValue(message, TransactionDto.class);
        } catch (JsonProcessingException e) {
            log.error("[KAFKA] Failed to parse raw transaction: {}", e.getMessage());
            publishError("unknown", message, e.getMessage());
            return;
        }

        String txId = tx.getTransactionId() != null ? tx.getTransactionId() : "unknown";
        ScoreResponse scoreResponse;
        try {
            scoreResponse = callScoringApi(tx);
        } catch (Exception e) {
            log.error("[KAFKA] FastAPI error for tx_id={}: {}", txId, e.getMessage());
            publishError(txId, message, e.getMessage());
            return;
        }

        ScoredTransactionEvent event = buildEvent(tx, scoreResponse);
        publishScored(event);

        log.info("[KAFKA] tx_id={} | decision={} | score={}",
                txId, event.decision(), event.mlScore());
    }

    private ScoreResponse callScoringApi(TransactionDto tx) {
        TransactionRequest request = toScoringRequest(tx);
        HttpHeaders headers = new HttpHeaders();
        headers.setContentType(MediaType.APPLICATION_JSON);
        HttpEntity<TransactionRequest> entity = new HttpEntity<>(request, headers);

        ResponseEntity<ScoreResponse> response = restTemplate.postForEntity(
                scoringApiUrl + "/score-transaction",
                entity,
                ScoreResponse.class
        );
        if (!response.getStatusCode().is2xxSuccessful() || response.getBody() == null) {
            throw new RestClientException("Unexpected response from scoring API");
        }
        return response.getBody();
    }

    private TransactionRequest toScoringRequest(TransactionDto tx) {
        TransactionRequest request = new TransactionRequest();
        request.setNameOrig(tx.getNameOrig());
        request.setAmount(tx.getAmount());
        request.setOldbalanceOrg(tx.getOldbalanceOrg());
        request.setNewbalanceOrig(tx.getNewbalanceOrig());
        request.setOldbalanceDest(tx.getOldbalanceDest() != null ? tx.getOldbalanceDest() : 0.0);
        request.setNewbalanceDest(tx.getNewbalanceDest() != null ? tx.getNewbalanceDest() : 0.0);
        request.setType(tx.getType());
        return request;
    }

    private ScoredTransactionEvent buildEvent(TransactionDto tx, ScoreResponse score) {
        double mlScore = score.getMlScore() != null ? score.getMlScore() : 0.0;
        List<String> reasons = score.getReasons() != null ? score.getReasons() : Collections.emptyList();
        int fraudLabel = tx.getIsFraudLabel() != null ? tx.getIsFraudLabel() : 0;

        return new ScoredTransactionEvent(
                tx.getTransactionId(),
                tx.getType(),
                tx.getAmount() != null ? tx.getAmount() : 0.0,
                tx.getNameOrig(),
                tx.getNameDest(),
                score.getDecision() != null ? score.getDecision() : "UNKNOWN",
                mlScore,
                score.getRuleDecision(),
                reasons,
                tx.getTimestamp(),
                fraudLabel
        );
    }

    private void publishError(String txId, String rawMessage, String errorMessage) {
        TransactionDto tx;
        try {
            tx = objectMapper.readValue(rawMessage, TransactionDto.class);
        } catch (JsonProcessingException e) {
            tx = new TransactionDto();
            tx.setTransactionId(txId);
        }

        ScoredTransactionEvent event = new ScoredTransactionEvent(
                tx.getTransactionId() != null ? tx.getTransactionId() : txId,
                tx.getType(),
                tx.getAmount() != null ? tx.getAmount() : 0.0,
                tx.getNameOrig(),
                tx.getNameDest(),
                "ERROR",
                -1.0,
                null,
                List.of(errorMessage),
                tx.getTimestamp(),
                tx.getIsFraudLabel() != null ? tx.getIsFraudLabel() : 0
        );
        publishScored(event);
        log.info("[KAFKA] tx_id={} | decision=ERROR | score=-1.0", event.transactionId());
    }

    private void publishScored(ScoredTransactionEvent event) {
        try {
            String payload = objectMapper.writeValueAsString(event);
            String key = event.transactionId() != null ? event.transactionId() : "unknown";
            kafkaTemplate.send(TOPIC_SCORED, key, payload);
        } catch (JsonProcessingException e) {
            log.error("[KAFKA] Failed to serialize scored event tx_id={}: {}",
                    event.transactionId(), e.getMessage());
        }
    }
}
