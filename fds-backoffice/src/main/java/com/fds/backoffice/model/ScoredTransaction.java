package com.fds.backoffice.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.PrePersist;
import jakarta.persistence.Table;

import java.time.Instant;

@Entity
@Table(name = "scored_transaction")
public class ScoredTransaction {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    private String nameOrig;
    private Double amount;
    private Double oldbalanceOrg;
    private Double newbalanceOrig;
    private String type;

    private String decision;
    private String ruleDecision;
    private String mlDecision;
    private Double mlScore;

    private Long latencyMs;

    @Column(columnDefinition = "CLOB")
    private String rawRequestJson;

    @Column(columnDefinition = "CLOB")
    private String rawResponseJson;

    private Instant createdAt;

    @PrePersist
    void onCreate() {
        createdAt = Instant.now();
    }

    public Long getId() {
        return id;
    }

    public void setId(Long id) {
        this.id = id;
    }

    public String getNameOrig() {
        return nameOrig;
    }

    public void setNameOrig(String nameOrig) {
        this.nameOrig = nameOrig;
    }

    public Double getAmount() {
        return amount;
    }

    public void setAmount(Double amount) {
        this.amount = amount;
    }

    public Double getOldbalanceOrg() {
        return oldbalanceOrg;
    }

    public void setOldbalanceOrg(Double oldbalanceOrg) {
        this.oldbalanceOrg = oldbalanceOrg;
    }

    public Double getNewbalanceOrig() {
        return newbalanceOrig;
    }

    public void setNewbalanceOrig(Double newbalanceOrig) {
        this.newbalanceOrig = newbalanceOrig;
    }

    public String getType() {
        return type;
    }

    public void setType(String type) {
        this.type = type;
    }

    public String getDecision() {
        return decision;
    }

    public void setDecision(String decision) {
        this.decision = decision;
    }

    public String getRuleDecision() {
        return ruleDecision;
    }

    public void setRuleDecision(String ruleDecision) {
        this.ruleDecision = ruleDecision;
    }

    public String getMlDecision() {
        return mlDecision;
    }

    public void setMlDecision(String mlDecision) {
        this.mlDecision = mlDecision;
    }

    public Double getMlScore() {
        return mlScore;
    }

    public void setMlScore(Double mlScore) {
        this.mlScore = mlScore;
    }

    public Long getLatencyMs() {
        return latencyMs;
    }

    public void setLatencyMs(Long latencyMs) {
        this.latencyMs = latencyMs;
    }

    public String getRawRequestJson() {
        return rawRequestJson;
    }

    public void setRawRequestJson(String rawRequestJson) {
        this.rawRequestJson = rawRequestJson;
    }

    public String getRawResponseJson() {
        return rawResponseJson;
    }

    public void setRawResponseJson(String rawResponseJson) {
        this.rawResponseJson = rawResponseJson;
    }

    public Instant getCreatedAt() {
        return createdAt;
    }

    public void setCreatedAt(Instant createdAt) {
        this.createdAt = createdAt;
    }
}
