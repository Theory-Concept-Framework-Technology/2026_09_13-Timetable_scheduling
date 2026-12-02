// CI/CD for the diet-roster alerts: test -> build image -> deploy the Telegram worker on the DigitalOcean droplet.
//
// Assumes Jenkins runs ON the droplet (143.244.128.22) and the `jenkins` user can run docker
// (one-time setup: deploy/server-setup.sh, full runbook: deploy/JENKINS.md, bot setup: telegram/01_SETUP.md).
//
// Jenkins credentials (Manage Jenkins -> Credentials -> "Secret text"):
//   diet-telegram-token     bot token from @BotFather (treat as a password)
//   diet-telegram-chat-id   the family group's id (negative number). First build: use 0, then run
//                           `docker exec diet-roster-1 python -m roster telegram-whoami` and update it.
pipeline {
  agent any

  options {
    timestamps()
    disableConcurrentBuilds()
    timeout(time: 20, unit: 'MINUTES')
    buildDiscarder(logRotator(numToKeepStr: '10'))
  }

  parameters {
    string(name: 'START_DATE', defaultValue: '', description: 'Plan day 1 (YYYY-MM-DD). Empty = keep roster/data/targets.yaml')
    booleanParam(name: 'SEND_TEST', defaultValue: false, description: 'Send one "Telegram connected" test card after deploy')
    string(name: 'ALLOWED_USER_IDS', defaultValue: '', description: 'Optional comma list of Telegram user ids allowed to log readings. Empty = any group member')
    booleanParam(name: 'SILENT_MEALS', defaultValue: false, description: 'Meal cards arrive without sound (sugar checks always ring)')
  }

  environment {
    COMPOSE = 'docker compose -p diet -f docker-compose.prod.yml'
    IMAGE_TAG = "${env.BUILD_NUMBER}"
  }

  stages {
    stage('Tooling check') {
      steps {
        sh 'docker version --format "docker {{.Server.Version}}" && docker compose version && free -m'
      }
    }

    stage('Test') {
      steps {
        // read-only mount + copy: root-owned build files never land in the Jenkins workspace
        sh '''
          docker run --rm -v "$PWD/roster:/src:ro" python:3.12-slim sh -c \
            "cp -r /src /tmp/r && cd /tmp/r && pip install -q --disable-pip-version-check '.[test]' && python -m pytest -q -p no:cacheprovider && python -m roster validate"
        '''
      }
    }

    stage('Build image') {
      steps {
        sh 'docker build -t diet-roster:${IMAGE_TAG} -t diet-roster:latest .'
      }
    }

    stage('Deploy') {
      when { expression { env.BRANCH_NAME == null || env.BRANCH_NAME == 'main' || env.BRANCH_NAME == 'DietPlanner_v2' || env.BRANCH_NAME == 'dev' || env.BRANCH_NAME == 'DietPlanner_telegram_deploy'} }
      steps {
        withCredentials([
          string(credentialsId: 'diet-telegram-token',   variable: 'TELEGRAM_BOT_TOKEN'),
          string(credentialsId: 'diet-telegram-chat-id', variable: 'TELEGRAM_CHAT_ID')
        ]) {
          sh '''
            set +x
            set -eu
            case "$TELEGRAM_BOT_TOKEN" in [0-9]*:*) ;; *) echo "diet-telegram-token does not look like a BotFather token (123456789:AAH...)"; exit 1 ;; esac
            case "$TELEGRAM_CHAT_ID" in -[0-9]*|[0-9]*) ;; *) echo "diet-telegram-chat-id must be a number (negative for groups)"; exit 1 ;; esac

            export TELEGRAM_ALLOWED_USER_IDS="${ALLOWED_USER_IDS:-}"
            export TELEGRAM_SILENT_MEALS="${SILENT_MEALS:-false}"
            export ROSTER_START_DATE="${START_DATE:-}"

            ${COMPOSE} config --quiet
            set -x
            ${COMPOSE} up -d --build --remove-orphans
          '''
        }
      }
    }

    stage('Verify') {
      when { expression { env.BRANCH_NAME == null || env.BRANCH_NAME == 'main' || env.BRANCH_NAME == 'DietPlanner_v2' || env.BRANCH_NAME == 'dev' || env.BRANCH_NAME == 'DietPlanner_telegram_deploy'} }
      steps {
        withCredentials([
          string(credentialsId: 'diet-telegram-chat-id', variable: 'TELEGRAM_CHAT_ID')
        ]) {
          sh '''
            set +x
            set -eu
            # the worker is up and the plan is valid (status prints token set/NOT SET, never the token)
            for i in $(seq 1 30); do
              [ "$(docker inspect -f '{{.State.Running}}' diet-roster-1)" = true ] && break
              sleep 2
            done
            [ "$(docker inspect -f '{{.State.Running}}' diet-roster-1)" = true ] || { echo "worker is not running"; docker logs --tail 50 diet-roster-1; exit 1; }
            docker exec diet-roster-1 python -m roster status | tee /tmp/roster-status.$$
            grep -q "token set" /tmp/roster-status.$$ || { echo "Telegram token is not set in the container"; rm -f /tmp/roster-status.$$; exit 1; }
            rm -f /tmp/roster-status.$$
            if [ "$TELEGRAM_CHAT_ID" = 0 ]; then
              echo "BOOTSTRAP: chat id is still 0. Send /start@<BotName> in the group, run"
              echo "  docker exec diet-roster-1 python -m roster telegram-whoami"
              echo "then put the group id in the diet-telegram-chat-id credential and re-run this job."
            fi
          '''
        }
        script {
          if (params.SEND_TEST) {
            sh """docker exec diet-roster-1 sh -c 'if [ "\$TELEGRAM_CHAT_ID" = 0 ]; then echo "SEND_TEST skipped: chat id is still 0. Run telegram-whoami, update diet-telegram-chat-id, then rebuild."; else python -m roster telegram-test; fi'"""
          }
        }
      }
    }
  }

  post {
    success {
      sh 'docker image prune -f --filter "until=72h" || true'
      echo "Deployed. Telegram: the bot posts to the configured group on the plan schedule; reply to a sugar-check card with a number to log it."
    }
    failure {
      sh '${COMPOSE} ps || true; ${COMPOSE} logs --tail 40 || true'
    }
  }
}
