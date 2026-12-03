locals {
  rds_freeable_memory_low_bytes = 858993459 # ~10% of Aurora Serverless v2 min_capacity floor (4 ACU = 8 GiB).
  rds_connections_high_count    = 720       # ~80% of Postgres default max_connections at 8 GiB (~900).
}

module "rds" {
  # source                                = "../../i-dot-ai-core-terraform-modules//modules/infrastructure/rds"
  source                                = "git::https://github.com/i-dot-ai/i-dot-ai-core-terraform-modules.git//modules/infrastructure/rds?ref=v4.4.0-rds"
  db_name                               = "consultations" # DO NOT CHANGE THIS!
  kms_secrets_arn                       = data.terraform_remote_state.platform.outputs.kms_key_arn
  name                                  = local.name
  public_subnet_ids_list                = data.terraform_remote_state.vpc.outputs.public_subnets
  vpc_id                                = data.terraform_remote_state.vpc.outputs.vpc_id
  engine                                = "aurora-postgresql"
  engine_version                        = "16.11"
  family                                = null
  engine_mode                           = "provisioned"
  aurora_min_scaling                    = var.env == "prod" ? 8 : 4
  aurora_max_scaling                    = var.env == "prod" ? 64 : 16
  aurora_instance_count                 = var.env == "prod" ? 4 : 2
  deletion_protection                   = var.env == "dev" ? false : true
  env                                   = var.env
  rds_vpn_access_ips                    = data.aws_wafv2_ip_set.ip_whitelist_internal.addresses
  enable_performance_insights           = var.env == "dev" ? false : true
  performance_insights_retention_period = var.env == "dev" ? null : 7
  service_sg_ids = concat(
    [module.backend.ecs_sg_id],
    [for w in module.worker : w.ecs_sg_id]
  )
}

module "rds_alarms" {
  # source         = "../../i-dot-ai-core-terraform-modules//modules/observability/rds-alarms"
  source         = "git::https://github.com/i-dot-ai/i-dot-ai-core-terraform-modules.git//modules/observability/rds-alarms?ref=v1.0.0-rds-alarms"
  name           = local.name
  sns_topic_arns = [module.sns_topic.sns_topic_arn]

  rds_metadata = {
    engine                 = module.rds.engine
    is_aurora              = module.rds.is_aurora
    db_instance_identifier = module.rds.db_instance_identifier
    db_cluster_identifier  = module.rds.db_cluster_identifier
    aurora_instance_count  = module.rds.aurora_instance_count
    storage_type           = module.rds.storage_type
  }

  alarms_config = {
    freeable_memory_low = {
      threshold = local.rds_freeable_memory_low_bytes
    }
    database_connections_high = {
      threshold = local.rds_connections_high_count
    }
  }
}
