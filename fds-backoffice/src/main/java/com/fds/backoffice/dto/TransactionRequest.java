package com.fds.backoffice.dto;

public class TransactionRequest {
    
    private String nameOrig;
    private Double amount;
    private Double oldbalanceOrg;
    private Double newbalanceOrig;
    private Double oldbalanceDest = 0.0;
    private Double newbalanceDest = 0.0;
    private String type;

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

    public Double getOldbalanceDest() {
        return oldbalanceDest;
    }

    public void setOldbalanceDest(Double oldbalanceDest) {
        this.oldbalanceDest = oldbalanceDest;
    }

    public Double getNewbalanceDest() {
        return newbalanceDest;
    }

    public void setNewbalanceDest(Double newbalanceDest) {
        this.newbalanceDest = newbalanceDest;
    }

    public String getType() {
        return type;
    }

    public void setType(String type) {
        this.type = type;
    }
}
