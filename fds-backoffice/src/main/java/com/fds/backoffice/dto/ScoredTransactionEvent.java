package com.fds.backoffice.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

@JsonIgnoreProperties(ignoreUnknown = true)
public record ScoredTransactionEvent(
        String transactionId,
        String type,
        double amount,
        String nameOrig,
        String nameDest,
        String decision,
        double mlScore,
        String ruleDecision,
        List<String> reasons,
        String timestamp,
        int isFraudLabel
) {
}
