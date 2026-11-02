package com.fds.backoffice.service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.fds.backoffice.dto.ScoreResponse;
import com.fds.backoffice.dto.TransactionRequest;
import com.fds.backoffice.model.ScoredTransaction;
import com.fds.backoffice.repository.ScoredTransactionRepository;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestClient;
import java.nio.charset.StandardCharsets;
import org.springframework.http.client.SimpleClientHttpRequestFactory;


@Service
public class ScoringGatewayService {

    private final RestClient scoringRestClient;
    private final ScoredTransactionRepository repository;
    private final ObjectMapper objectMapper;

public ScoringGatewayService(
        @Value("${scoring.api.url}") String scoringApiUrl,
        ScoredTransactionRepository repository,
        ObjectMapper objectMapper) {
   this.scoringRestClient = RestClient.builder()
        .baseUrl(scoringApiUrl)
        .requestFactory(new SimpleClientHttpRequestFactory())
        .requestInterceptor((req, body, exec) -> {
            System.out.println("=== OUTGOING REQUEST ===");
            System.out.println("URI: " + req.getURI());
            System.out.println("Method: " + req.getMethod());
            System.out.println("Headers: " + req.getHeaders());
            System.out.println("Body: " + new String(body, StandardCharsets.UTF_8));
            var response = exec.execute(req, body);
            System.out.println("=== RESPONSE STATUS === " + response.getStatusCode());
            return response;
        })
        .build();
    this.repository = repository;
    this.objectMapper = objectMapper;
}

public ScoredTransaction scoreAndSave(TransactionRequest request) {
    long start = System.currentTimeMillis();
    String rawRequestJson = toJson(request);
    System.out.println("Sending to FastAPI: " + rawRequestJson);

    ScoreResponse response;
    try {
        response = scoringRestClient.post()
                .uri("/score-transaction")
                .contentType(MediaType.APPLICATION_JSON)
                .body(rawRequestJson)
                .retrieve()
                .body(ScoreResponse.class);
    } catch (org.springframework.web.client.RestClientResponseException e) {
        System.out.println("=== FASTAPI ERROR ===");
        System.out.println("Status: " + e.getStatusCode());
        System.out.println("Response body: " + e.getResponseBodyAsString());
        throw e;
    }

    long latencyMs = System.currentTimeMillis() - start;
    String rawResponseJson = toJson(response);

    ScoredTransaction entity = new ScoredTransaction();
    entity.setNameOrig(request.getNameOrig());
    entity.setAmount(request.getAmount());
    entity.setOldbalanceOrg(request.getOldbalanceOrg());
    entity.setNewbalanceOrig(request.getNewbalanceOrig());
    entity.setType(request.getType());
    entity.setDecision(response.getDecision());
    entity.setRuleDecision(response.getRuleDecision());
    entity.setMlDecision(response.getMlDecision());
    entity.setMlScore(response.getMlScore());
    entity.setLatencyMs(latencyMs);
    entity.setRawRequestJson(rawRequestJson);
    entity.setRawResponseJson(rawResponseJson);

    return repository.save(entity);
}

    private String toJson(Object value) {
        try {
            return objectMapper.writeValueAsString(value);
        } catch (JsonProcessingException e) {
            throw new IllegalStateException("JSON serialization failed", e);
        }
    }
}
