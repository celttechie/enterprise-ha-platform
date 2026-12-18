import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter, Rate } from 'k6/metrics';

const TARGET_URL = (__ENV.TARGET_URL || 'http://127.0.0.1:18080').replace(/\/$/, '');
const LOAD_PROFILE = (__ENV.LOAD_PROFILE || 'surge').toLowerCase();

const ingestJobsSent = new Counter('ingest_jobs_sent');
const ingest2xxRate = new Rate('ingest_2xx_rate');

const SCENARIOS = {
  surge: {
    black_friday_surge: {
      executor: 'ramping-arrival-rate',
      startRate: 50,
      timeUnit: '1s',
      preAllocatedVUs: 100,
      maxVUs: 600,
      stages: [
        { duration: '20s', target: 500 },
        { duration: '30s', target: 2000 },
        { duration: '40s', target: 2000 },
        { duration: '30s', target: 0 },
      ],
    },
  },
  smoke: {
    smoke_check: {
      executor: 'constant-vus',
      vus: 10,
      duration: '10s',
    },
  },
};

export const options = {
  scenarios: SCENARIOS[LOAD_PROFILE] || SCENARIOS.surge,
  thresholds: {
    http_req_failed: ['rate<0.001'],
    http_req_duration: ['p(95)<500'],
    ingest_2xx_rate: ['rate>0.999'],
  },
};

export default function () {
  if (Math.random() < 0.9) {
    const payload = JSON.stringify({
      order_id: `k6-${__VU}-${__ITER}`,
      source: `k6-${LOAD_PROFILE}`,
    });
    const res = http.post(`${TARGET_URL}/ingest`, payload, {
      headers: { 'Content-Type': 'application/json' },
      tags: { endpoint: 'ingest' },
    });
    const ok = check(res, {
      'ingest status is 202': (r) => r.status === 202,
      'ingest queued is true': (r) => {
        try {
          return JSON.parse(r.body).queued === true;
        } catch (_err) {
          return false;
        }
      },
    });
    ingest2xxRate.add(ok);
    if (ok) {
      ingestJobsSent.add(1);
    }
  } else {
    const res = http.get(`${TARGET_URL}/healthz`, {
      tags: { endpoint: 'healthz' },
    });
    const ok = check(res, {
      'healthz status is 200': (r) => r.status === 200,
    });
    ingest2xxRate.add(ok);
  }

  if (LOAD_PROFILE === 'smoke') {
    sleep(0.1);
  }
}
