locals {
  backend_port  = 8000
  frontend_port = 3000

  data_setup_v2_enabled = true

  base_env_vars = {
    "ENVIRONMENT"                 = terraform.workspace
    "DEBUG"                       = var.env == "prod" ? false : true
    "REPO"                        = var.project_name
    "AWS_ACCOUNT_ID"              = data.aws_caller_identity.current.account_id
    # OTel PoC is dev only; other envs (prod included) stay Sentry-only.
    "OTEL_ENABLED"                = false
    "OTEL_EXPORTER_OTLP_ENDPOINT" = local.otel_exporter_otlp_endpoint
  }

  django_env_vars = {
    "LLM_GATEWAY_URL"                    = local.llm_gateway_url
    "DOMAIN_NAME"                        = local.host,
    "REDIS_HOST"                         = module.elasticache.redis_address
    "REDIS_PORT"                         = module.elasticache.redis_port
    "ASSIGN_THEMES_BATCH_JOB_NAME"       = "${local.name}-assign-themes-job"
    "ASSIGN_THEMES_BATCH_JOB_QUEUE"      = module.batch_job_mapping.job_queue_name
    "ASSIGN_THEMES_BATCH_JOB_DEFINITION" = module.batch_job_mapping.job_definition_name
    "FIND_THEMES_BATCH_JOB_NAME"         = "${local.name}-find-themes-job"
    "FIND_THEMES_BATCH_JOB_QUEUE"        = module.batch_job_sign_off.job_queue_name
    "FIND_THEMES_BATCH_JOB_DEFINITION"   = module.batch_job_sign_off.job_definition_name
  }

  additional_policy_arns = { for idx, arn in [aws_iam_policy.ecs_exec_custom_policy.arn] : idx => arn }
}

module "backend" {
  name = "${local.name}-backend"
  # checkov:skip=CKV_SECRET_4:Skip secret check as these have to be used within the Github Action
  # checkov:skip=CKV_TF_1: We're using semantic versions instead of commit hash
  #source                      = "../../i-dot-ai-core-terraform-modules//modules/infrastructure/ecs" # For testing local changes
  source                        = "git::https://github.com/i-dot-ai/i-dot-ai-core-terraform-modules.git//modules/infrastructure/ecs?ref=v7.0.1-ecs"
  image_tag                     = data.aws_ssm_parameter.image_tags["backend"].value
  ecr_repository_uri            = "${data.aws_caller_identity.current.account_id}.dkr.ecr.${data.aws_region.current.id}.amazonaws.com/${var.project_name}-backend"
  vpc_id                        = data.terraform_remote_state.vpc.outputs.vpc_id
  private_subnets               = data.terraform_remote_state.vpc.outputs.private_subnets
  host                          = local.host_backend
  load_balancer_security_group  = module.load_balancer.load_balancer_security_group_id
  aws_lb_arn                    = module.load_balancer.alb_arn
  ecs_cluster_id                = data.terraform_remote_state.platform.outputs.ecs_cluster_id
  ecs_cluster_name              = data.terraform_remote_state.platform.outputs.ecs_cluster_name
  task_additional_iam_policies  = local.additional_policy_arns
  certificate_arn               = module.acm_certificate.arn
  target_group_name_override    = "${var.project_name}-backend-${var.env}-tg"
  permissions_boundary_name     = "infra/i-dot-ai-${var.env}-${var.project_name}-perms-boundary-app"
  https_listener_arn            = module.frontend.https_listener_arn
  service_discovery_service_arn = aws_service_discovery_service.service_discovery_service.arn
  create_networking             = false
  create_listener               = false

  additional_security_group_ingress = [
    {
      purpose          = "Frontend to backend container port"
      port             = local.backend_port
      additional_sg_id = module.frontend.ecs_sg_id
    }
  ]

  environment_variables = merge(local.base_env_vars, local.django_env_vars, {
    "APP_NAME"                 = var.project_name
    "EXECUTION_CONTEXT"        = "backend"
    "OTEL_SERVICE_NAME"        = "consult-backend"
    "DOCKER_BUILDER_CONTAINER" = "${var.project_name}-backend"
    "SENTRY_DSN"               = var.backend_sentry_dsn
    "SENTRY_RELEASE"           = data.aws_ssm_parameter.image_tags["backend"].value
    "DATA_SETUP_V2_ENABLED"    = local.data_setup_v2_enabled
  })

  secrets = [
    for k, v in aws_ssm_parameter.env_secrets : {
      name      = regex("([^/]+$)", v.arn)[0], # Extract right-most string (param name) after the final slash
      valueFrom = v.arn
    }
  ]

  container_port = local.backend_port

  health_check = {
    accepted_response   = 200
    path                = "/api/health"
    interval            = 20
    timeout             = 17
    healthy_threshold   = 2
    unhealthy_threshold = 4
    port                = local.backend_port
  }

  additional_execution_role_tags = {
    "RolePassableByRunner" = "True"
  }
  entrypoint = ["./start.sh"]

  memory = 8192
  cpu    = 1024
}

module "frontend" {
  name                         = "${local.name}-frontend"
  # checkov:skip=CKV_SECRET_4:Skip secret check as these have to be used within the Github Action
  # checkov:skip=CKV_TF_1: We're using semantic versions instead of commit hash
  #source                      = "../../i-dot-ai-core-terraform-modules//modules/infrastructure/ecs" # For testing local changes
  source                       = "git::https://github.com/i-dot-ai/i-dot-ai-core-terraform-modules.git//modules/infrastructure/ecs?ref=v7.1.0-ecs"
  image_tag                    = data.aws_ssm_parameter.image_tags["frontend"].value
  ecr_repository_uri           = "${data.aws_caller_identity.current.account_id}.dkr.ecr.${data.aws_region.current.id}.amazonaws.com/${var.project_name}-frontend"
  vpc_id                       = data.terraform_remote_state.vpc.outputs.vpc_id
  private_subnets              = data.terraform_remote_state.vpc.outputs.private_subnets
  host                         = local.host
  public_host                  = var.edge_networking_enabled ? local.public_host : null
  load_balancer_security_group = module.load_balancer.load_balancer_security_group_id
  aws_lb_arn                   = module.load_balancer.alb_arn
  ecs_cluster_id               = data.terraform_remote_state.platform.outputs.ecs_cluster_id
  ecs_cluster_name             = data.terraform_remote_state.platform.outputs.ecs_cluster_name
  create_listener              = true
  certificate_arn              = data.terraform_remote_state.universal.outputs.certificate_arn
  target_group_name_override   = "${var.project_name}-frontend-${var.env}-tg"
  permissions_boundary_name    = "infra/i-dot-ai-${var.env}-${var.project_name}-perms-boundary-app"

  environment_variables = merge(local.base_env_vars, {
    "PUBLIC_ENVIRONMENT"           = var.env
    "PUBLIC_BACKEND_URL"           = "http://${aws_service_discovery_service.service_discovery_service.name}.${aws_service_discovery_private_dns_namespace.private_dns_namespace.name}:${local.backend_port}",
    "BACKEND_URL"                  = "http://${aws_service_discovery_service.service_discovery_service.name}.${aws_service_discovery_private_dns_namespace.private_dns_namespace.name}:${local.backend_port}",
    "APP_NAME"                     = var.project_name
    "EXECUTION_CONTEXT"            = "ecs"
    "OTEL_SERVICE_NAME"            = "consult-frontend"
    "DOCKER_BUILDER_CONTAINER"     = "${var.project_name}-frontend",
    "PUBLIC_LANGFUSE_URL"          = "https://core-langfuse.i.ai.gov.uk/",
    "PUBLIC_HOMEPAGE_URL"          = "https://${local.host}",
    "SENTRY_RELEASE"               = data.aws_ssm_parameter.image_tags["frontend"].value
    "PUBLIC_DATA_SETUP_V2_ENABLED" = local.data_setup_v2_enabled
  })

  secrets = [
    for k, v in aws_ssm_parameter.env_secrets : {
      name      = regex("([^/]+$)", v.arn)[0], # Extract right-most string (param name) after the final slash
      valueFrom = v.arn
    }
  ]

  container_port = local.frontend_port
  cpu            = 1024
  memory         = 4096

  health_check = {
    accepted_response   = 200
    interval            = 20
    timeout             = 17
    healthy_threshold   = 2
    unhealthy_threshold = 4
    port                = local.frontend_port
    path                = "/health"
  }

  authenticate_gds_internal_access = {
    enabled : true,
    client_id : aws_ssm_parameter.oidc_secrets["client_id"].value,
    client_secret : aws_ssm_parameter.oidc_secrets["client_secret"].value,
    api_version : "v2", # migrate to OIDC-standard /oauth2/* endpoints
  }

  task_additional_iam_policies = local.additional_policy_arns
  entrypoint = ["npm", "start"]
}

# Split so a long pipeline job can never occupy every worker: "general" stays
# free for lightweight jobs. Its name is unchanged to avoid replacing
# the running service. Target group names are set explicitly because the module
# truncates long names to 28 characters, which gave both groups the same name in
# preprod and prod (the limit is 32).
locals {
  worker_groups = {
    general = {
      name         = "${local.name}-worker"
      queues       = "default"
      task_count   = 1
      target_group = "${local.name}-gen-tg"
    }
    pipeline = {
      name         = "${local.name}-worker-pipeline"
      queues       = "default pipeline"
      task_count   = 2
      target_group = "${local.name}-pl-tg"
    }
  }
}

# Remove once every environment has applied this change.
moved {
  from = module.worker
  to   = module.worker["general"]
}

module "worker" {
  for_each = local.worker_groups
  name     = each.value.name
  # checkov:skip=CKV_SECRET_4:Skip secret check as these have to be used within the Github Action
  # checkov:skip=CKV_TF_1: We're using semantic versions instead of commit hash
  #source                      = "../../i-dot-ai-core-terraform-modules//modules/infrastructure/ecs" # For testing local changes
  source                       = "git::https://github.com/i-dot-ai/i-dot-ai-core-terraform-modules.git//modules/infrastructure/ecs?ref=v7.0.1-ecs"
  image_tag                    = data.aws_ssm_parameter.image_tags["backend"].value
  ecr_repository_uri           = "${data.aws_caller_identity.current.account_id}.dkr.ecr.${data.aws_region.current.id}.amazonaws.com/${var.project_name}-backend"
  vpc_id                       = data.terraform_remote_state.vpc.outputs.vpc_id
  private_subnets              = data.terraform_remote_state.vpc.outputs.private_subnets
  host                         = local.host_backend
  load_balancer_security_group = module.load_balancer.load_balancer_security_group_id
  aws_lb_arn                   = module.load_balancer.alb_arn
  ecs_cluster_id               = data.terraform_remote_state.platform.outputs.ecs_cluster_id
  ecs_cluster_name             = data.terraform_remote_state.platform.outputs.ecs_cluster_name
  task_additional_iam_policies = local.additional_policy_arns
  permissions_boundary_name    = "infra/i-dot-ai-${var.env}-${var.project_name}-perms-boundary-app"
  target_group_name_override   = each.value.target_group
  certificate_arn              = module.acm_certificate.arn
  create_networking            = false
  create_listener              = false

  environment_variables = merge(local.base_env_vars, local.django_env_vars, {
    "APP_NAME"                 = var.project_name
    "EXECUTION_CONTEXT"        = "worker"
    "RQ_QUEUES"                = each.value.queues
    "OTEL_SERVICE_NAME"        = "consult-worker-${each.key}"
    "DOCKER_BUILDER_CONTAINER" = "${var.project_name}-worker"
    "SENTRY_DSN"               = var.backend_sentry_dsn
    "SENTRY_RELEASE"           = data.aws_ssm_parameter.image_tags["backend"].value
  })

  secrets = [
    for k, v in aws_ssm_parameter.env_secrets : {
      name      = regex("([^/]+$)", v.arn)[0], # Extract right-most string (param name) after the final slash
      valueFrom = v.arn
    }
  ]

  container_port = local.backend_port

  # The worker runs `manage.py rqworker` (backend/start-worker.sh), not an HTTP server, so
  # this uses a command-based container health check backed by the RQ worker's own Redis
  # heartbeat rather than an ALB-style HTTP probe.
  http_healthcheck = false
  container_healthcheck = {
    command     = ["CMD-SHELL", "venv/bin/python3.12 manage.py healthcheck_worker"]
    interval    = 20
    timeout     = 10
    retries     = 4
    startPeriod = 60
  }

  autoscaling_minimum_target = each.value.task_count
  autoscaling_maximum_target = each.value.task_count
  desired_app_count          = each.value.task_count

  additional_execution_role_tags = {
    "RolePassableByRunner" = "True"
  }
  entrypoint = ["./start-worker.sh"]

  memory = 8192
  cpu    = 4096
}

resource "aws_service_discovery_private_dns_namespace" "private_dns_namespace" {
  name        = "${local.name}-internal"
  description = "${local.name} private dns namespace"
  vpc         = data.terraform_remote_state.vpc.outputs.vpc_id
}

resource "aws_service_discovery_service" "service_discovery_service" {
  name = "${local.name}-backend"

  dns_config {
    namespace_id = aws_service_discovery_private_dns_namespace.private_dns_namespace.id

    dns_records {
      ttl  = 10
      type = "A"
    }

    routing_policy = "MULTIVALUE"
  }

  health_check_custom_config {
    failure_threshold = 1
  }
}

module "sns_topic" {
  # checkov:skip=CKV_TF_1: We're using semantic versions instead of commit hash
  # source                       = "../../i-dot-ai-core-terraform-modules/modules/observability/cloudwatch-slack-integration"
  source        = "git::https://github.com/i-dot-ai/i-dot-ai-core-terraform-modules.git//modules/observability/cloudwatch-slack-integration?ref=v2.2.0-cloudwatch-slack-integration"
  name          = local.name
  slack_webhook = data.aws_secretsmanager_secret_version.platform_slack_webhook.secret_string

  permissions_boundary_name = "infra/i-dot-ai-${var.env}-${var.project_name}-perms-boundary-app"

  # TODO(PRO-504): revisit once the observability stack is ready; point this at
  # the RDS dashboard there instead of the runbook.
  alert_links = {
    "Runbook" = "https://github.com/i-dot-ai/consult/blob/main/RUNBOOK.md"
  }
}

module "backend-ecs-alarm" {
  # checkov:skip=CKV_TF_1: We're using semantic versions instead of commit hash
  # source         = "../../i-dot-ai-core-terraform-modules/modules/observability/ecs-alarms"
  source         = "git::https://github.com/i-dot-ai/i-dot-ai-core-terraform-modules.git//modules/observability/ecs-alarms?ref=v2.0.0-ecs-alarms"
  name           = "${local.name}-backend"
  sns_topic_arns = [module.sns_topic.sns_topic_arn]

  ecs_metadata = {
    container_insights_enabled = data.terraform_remote_state.platform.outputs.container_insights_enabled
    cluster_name               = data.terraform_remote_state.platform.outputs.ecs_cluster_name
    service_name               = module.backend.ecs_service_name
    is_fargate                 = module.backend.is_fargate
    task_cpu                   = module.backend.task_cpu
    task_memory_mib            = module.backend.task_memory_mib
    ephemeral_storage_gib      = module.backend.ephemeral_storage_gib
  }

  alarms_config = {
    ephemeral_storage_high = {
      threshold = 90
    }
  }
}

module "frontend-ecs-alarm" {
  # checkov:skip=CKV_TF_1: We're using semantic versions instead of commit hash
  # source         = "../../i-dot-ai-core-terraform-modules/modules/observability/ecs-alarms"
  source         = "git::https://github.com/i-dot-ai/i-dot-ai-core-terraform-modules.git//modules/observability/ecs-alarms?ref=v2.0.0-ecs-alarms"
  name           = "${local.name}-frontend"
  sns_topic_arns = [module.sns_topic.sns_topic_arn]

  ecs_metadata = {
    container_insights_enabled = data.terraform_remote_state.platform.outputs.container_insights_enabled
    cluster_name               = data.terraform_remote_state.platform.outputs.ecs_cluster_name
    service_name               = module.frontend.ecs_service_name
    is_fargate                 = module.frontend.is_fargate
    task_cpu                   = module.frontend.task_cpu
    task_memory_mib            = module.frontend.task_memory_mib
    ephemeral_storage_gib      = module.frontend.ephemeral_storage_gib
  }

  alarms_config = {
    ephemeral_storage_high = {
      threshold = 90
    }
  }
}

# Worker is an RQ queue processor: bursty CPU by design (long-running jobs
# can pin a single task's CPU), pinned task counts with no autoscaling.
# Overrides raise the CPU alarms to tolerate legitimate job runs while
# keeping memory, availability, and placement alarms at their defaults.
module "worker-ecs-alarm" {
  for_each = local.worker_groups
  # checkov:skip=CKV_TF_1: We're using semantic versions instead of commit hash
  # source         = "../../i-dot-ai-core-terraform-modules/modules/observability/ecs-alarms"
  source         = "git::https://github.com/i-dot-ai/i-dot-ai-core-terraform-modules.git//modules/observability/ecs-alarms?ref=v2.0.0-ecs-alarms"
  name           = each.value.name
  sns_topic_arns = [module.sns_topic.sns_topic_arn]

  ecs_metadata = {
    container_insights_enabled = data.terraform_remote_state.platform.outputs.container_insights_enabled
    cluster_name               = data.terraform_remote_state.platform.outputs.ecs_cluster_name
    service_name               = module.worker[each.key].ecs_service_name
    is_fargate                 = module.worker[each.key].is_fargate
    task_cpu                   = module.worker[each.key].task_cpu
    task_memory_mib            = module.worker[each.key].task_memory_mib
    ephemeral_storage_gib      = module.worker[each.key].ephemeral_storage_gib
  }

  alarms_config = {
    cpu_high = {
      threshold = 95
    }

    task_cpu_high = {
      threshold = 95
    }

    ephemeral_storage_high = {
      threshold = 90
    }
  }
}

module "backend-alb-alarm" {
  # checkov:skip=CKV_TF_1: We're using semantic versions instead of commit hash
  # source                       = "../../i-dot-ai-core-terraform-modules/modules/observability/alb-alarms"
  source        = "git::https://github.com/i-dot-ai/i-dot-ai-core-terraform-modules.git//modules/observability/alb-alarms?ref=v1.1.0-alb-alarms"
  name          = "${local.name}-backend"
  alb_arn       = module.load_balancer.alb_arn
  target_group  = module.backend.aws_lb_target_group_name
  sns_topic_arn = [module.sns_topic.sns_topic_arn]
}

module "frontend-alb-alarm" {
  # checkov:skip=CKV_TF_1: We're using semantic versions instead of commit hash
  # source                       = "../../i-dot-ai-core-terraform-modules/modules/observability/alb-alarms"
  source        = "git::https://github.com/i-dot-ai/i-dot-ai-core-terraform-modules.git//modules/observability/alb-alarms?ref=v1.1.0-alb-alarms"
  name          = "${local.name}-frontend"
  alb_arn       = module.load_balancer.alb_arn
  target_group  = module.frontend.aws_lb_target_group_name
  sns_topic_arn = [module.sns_topic.sns_topic_arn]
}
