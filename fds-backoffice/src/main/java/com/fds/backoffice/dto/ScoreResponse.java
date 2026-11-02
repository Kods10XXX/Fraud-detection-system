package com.fds.backoffice.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

@JsonIgnoreProperties(ignoreUnknown = true)
public class ScoreResponse {

    private String decision;
    private List<String> reasons;

    @JsonProperty("rule_decision")
    private String ruleDecision;

    @JsonProperty("ml_decision")
    private String mlDecision;

    @JsonProperty("ml_score")
    private Double mlScore;

    public String getDecision() {
        return decision;
    }

    public void setDecision(String decision) {
        this.decision = decision;
    }

    public List<String> getReasons() {
        return reasons;
    }

    public void setReasons(List<String> reasons) {
        this.reasons = reasons;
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
}
