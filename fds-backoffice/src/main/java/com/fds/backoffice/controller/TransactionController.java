package com.fds.backoffice.controller;

import com.fds.backoffice.dto.TransactionRequest;
import com.fds.backoffice.model.ScoredTransaction;
import com.fds.backoffice.repository.ScoredTransactionRepository;
import com.fds.backoffice.service.ScoringGatewayService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;

@RestController
@RequestMapping("/api/transactions")
public class TransactionController {

    private final ScoringGatewayService scoringGatewayService;
    private final ScoredTransactionRepository repository;

    public TransactionController(
            ScoringGatewayService scoringGatewayService,
            ScoredTransactionRepository repository) {
        this.scoringGatewayService = scoringGatewayService;
        this.repository = repository;
    }

    @PostMapping
    public ScoredTransaction scoreTransaction(@RequestBody TransactionRequest request) {
        return scoringGatewayService.scoreAndSave(request);
    }

    @GetMapping
    public List<ScoredTransaction> listTransactions() {
        return repository.findAllByOrderByCreatedAtDesc();
    }
}
