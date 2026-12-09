package api_test

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"

	"{{ package_name }}/src/api"
)

func TestRoutes(t *testing.T) {
	handler := api.NewHandler()
	for path, want := range map[string]int{"/": 200, "/healthz": 200, "/missing": 404} {
		w := httptest.NewRecorder()
		handler.ServeHTTP(w, httptest.NewRequest(http.MethodGet, path, nil))
		if path == "/" {
			var greeting api.HealthResponse
			if err := json.Unmarshal(w.Body.Bytes(), &greeting); err != nil || greeting.Message != "Hello World" {
				t.Errorf("unexpected greeting %q", w.Body.String())
			}
		}
		if w.Code != want {
			t.Errorf("GET %s: got %d, want %d", path, w.Code, want)
		}
	}
}
