package com.fds.backoffice.repository;

import com.fds.backoffice.model.ScoredTransaction;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface ScoredTransactionRepository extends JpaRepository<ScoredTransaction, Long> {

    List<ScoredTransaction> findAllByOrderByCreatedAtDesc();
}
