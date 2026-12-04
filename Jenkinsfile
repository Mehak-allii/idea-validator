// Delivery pipeline (Guide 8.2): runs after merge to main (SCM polling) and nightly (evaluation).
pipeline {
  agent any
  triggers {
    pollSCM('H/2 * * * *')   // GitHub webhooks cannot reach a laptop, so poll every 2 min
    cron('H 2 * * *')        // nightly full evaluation
  }
  options { timestamps(); disableConcurrentBuilds() }
  environment {
    TAG = "${env.GIT_COMMIT.take(7)}"
    REGISTRY = 'localhost:5000'
  }
  stages {
    stage('Checkout') { steps { checkout scm } }
    stage('Unit tests') {
      steps {
        sh '''
          python3 -m venv .venv && . .venv/bin/activate
          pip install -q -r requirements-dev.txt
          cd services/verdict && python -m pytest -q
        '''
      }
    }
    stage('Build')  { steps { sh './scripts/build_all.sh $TAG' } }
    stage('Push')   { steps { sh './scripts/push_images.sh $TAG' } }
    stage('Deploy') {
      steps {
        withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
          sh './scripts/deploy.sh $TAG'
        }
        script { env.DEPLOYED = 'true' }
      }
    }
    stage('Smoke') {
      steps {
        withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
          sh './scripts/smoke_test.sh'
        }
      }
    }
    stage('Nightly evaluation') {
      when { triggeredBy 'TimerTrigger' }
      steps {
        withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
          sh './scripts/run_eval_job.sh $TAG 8'
          archiveArtifacts artifacts: 'eval/results/agent_eval_*', allowEmptyArchive: true
        }
      }
    }
  }
  post {
    failure {
      echo 'Pipeline failed, nothing promoted'
      script {
        // Only roll back if this run already deployed (i.e. the smoke test failed)
        if (env.DEPLOYED == 'true') {
          withCredentials([file(credentialsId: 'kubeconfig', variable: 'KUBECONFIG')]) {
            sh 'for d in $(kubectl -n idea-validator get deploy -o name); do kubectl -n idea-validator rollout undo $d || true; done'
          }
        }
      }
    }
  }
}
