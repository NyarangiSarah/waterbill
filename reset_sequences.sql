-- Reset sequences for all target-related tables
SELECT setval('branch_target_parameters_id_seq', (SELECT COALESCE(MAX(id), 0) + 1 FROM branch_target_parameters), false);
SELECT setval('branch_targets_id_seq', (SELECT COALESCE(MAX(id), 0) + 1 FROM branch_targets), false);
SELECT setval('team_targets_id_seq', (SELECT COALESCE(MAX(id), 0) + 1 FROM team_targets), false);
