// CI/CD for the diet-roster alerts: test -> build image -> deploy (ntfy + worker) on the DigitalOcean droplet.
//
// Assumes Jenkins runs ON the droplet (143.244.128.22) and the `jenkins` user can run docker
// (one-time setup: deploy/server-setup.sh, full runbook: deploy/JENKINS.md).
//
// Jenkins credentials (Manage Jenkins -> Credentials -> "Secret text"):
//   diet-ntfy-topic      private topic name, e.g. diet-<random 20+ chars>
//   diet-ntfy-password   password of the ntfy login "diet" (used in the phone app)
//   diet-ntfy-token      access token for the worker: "tk_" + exactly 29 chars [a-z0-9]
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
    booleanParam(name: 'SEND_TEST', defaultValue: false, description: 'Send one "connected" test notification after deploy')
    string(name: 'UPSTREAM', defaultValue: '', description: 'iPhone only: https://ntfy.sh (instant delivery). Android: leave empty')
  }

  environment {
    SERVER_IP = '143.244.128.22'
    NTFY_PORT = '8095'
    NTFY_IMAGE = 'binwiederhier/ntfy:v2.38.2'
    NTFY_USER = 'diet'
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
      when { expression { env.BRANCH_NAME == null || env.BRANCH_NAME == 'main' || env.BRANCH_NAME == 'DietPlanner_v2'} }
      steps {
        withCredentials([
          string(credentialsId: 'diet-ntfy-topic',    variable: 'NTFY_TOPIC'),
          string(credentialsId: 'diet-ntfy-password', variable: 'NTFY_PASSWORD'),
          string(credentialsId: 'diet-ntfy-token',    variable: 'NTFY_TOKEN')
        ]) {
          sh '''
            set +x
            set -eu
            case "$NTFY_TOKEN" in tk_*) [ "${#NTFY_TOKEN}" -eq 32 ] || { echo "diet-ntfy-token must be tk_ + 29 chars"; exit 1; } ;; *) echo "diet-ntfy-token must start with tk_"; exit 1 ;; esac

            # ntfy provisions its users from env; it wants a bcrypt hash, not the plain password
            # (the command reads the password and its confirmation from stdin)
            HASH=$(printf '%s\\n%s\\n' "$NTFY_PASSWORD" "$NTFY_PASSWORD" | docker run --rm -i "$NTFY_IMAGE" user hash 2>/dev/null | tr -d ' \\r' | grep -o '\\$2[aby]\\$[^ ]*' | tail -n 1)
            case "$HASH" in '$2'*) ;; *) echo "could not hash the ntfy password"; exit 1 ;; esac

            export NTFY_BASE_URL="http://${SERVER_IP}:${NTFY_PORT}"
            export NTFY_AUTH_USERS="${NTFY_USER}:${HASH}:user"
            export NTFY_AUTH_ACCESS="${NTFY_USER}:${NTFY_TOPIC}:rw"
            export NTFY_AUTH_TOKENS="${NTFY_USER}:${NTFY_TOKEN}:roster-worker"
            export NTFY_UPSTREAM_BASE_URL="${UPSTREAM}"
            export ROSTER_START_DATE="${START_DATE}"

            set -x
            ${COMPOSE} config --quiet
            ${COMPOSE} up -d --build --remove-orphans
          '''
        }
      }
    }

    stage('Verify') {
      when { expression { env.BRANCH_NAME == null || env.BRANCH_NAME == 'main' || env.BRANCH_NAME == 'DietPlanner_v2'} }
      steps {
        withCredentials([
          string(credentialsId: 'diet-ntfy-topic', variable: 'NTFY_TOPIC'),
          string(credentialsId: 'diet-ntfy-token', variable: 'NTFY_TOKEN')
        ]) {
          sh '''
            set +x
            set -eu
            # 1. ntfy answers on its public port
            for i in $(seq 1 30); do
              curl -fsS "http://127.0.0.1:${NTFY_PORT}/v1/health" | grep -q '"healthy":true' && break
              [ "$i" = 30 ] && { echo "ntfy never became healthy"; docker logs --tail 50 diet-ntfy-1; exit 1; }
              sleep 2
            done
            echo "ntfy healthy"

            # 2. anonymous access must be refused (otherwise the topic is public)
            code=$(curl -s -o /dev/null -w '%{http_code}' -d probe "http://127.0.0.1:${NTFY_PORT}/${NTFY_TOPIC}")
            [ "$code" = 401 ] || [ "$code" = 403 ] || { echo "anonymous publish returned $code, expected 401/403"; exit 1; }
            echo "anonymous publish refused ($code)"

            # 3. the token works
            code=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer ${NTFY_TOKEN}" -d "Jenkins build ${BUILD_NUMBER}: deploy ok" -H "Title: diet-roster deployed" "http://127.0.0.1:${NTFY_PORT}/${NTFY_TOPIC}")
            [ "$code" = 200 ] || { echo "token publish returned $code"; exit 1; }
            echo "token publish ok"

            # 4. the worker is up and the plan is valid
            for i in $(seq 1 30); do
              [ "$(docker inspect -f '{{.State.Running}}' diet-roster-1)" = true ] && break
              sleep 2
            done
            docker exec diet-roster-1 python -m roster status
          '''
        }
        script {
          if (params.SEND_TEST) {
            sh 'docker exec diet-roster-1 python -m roster test-notify'
          }
        }
      }
    }
  }

  post {
    success {
      sh 'docker image prune -f --filter "until=72h" || true'
      echo "Deployed. Phone: ntfy app -> server http://${SERVER_IP}:${NTFY_PORT}, user ${NTFY_USER}, subscribe to your private topic."
    }
    failure {
      sh '${COMPOSE} ps || true; ${COMPOSE} logs --tail 40 || true'
    }
  }
}
