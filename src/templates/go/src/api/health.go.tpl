package api

import (
	"encoding/json"
	"net/http"
)

type HealthResponse struct {
	Message string `json:"message"`
}

func Health() HealthResponse {
	return HealthResponse{Message: "Hello World"}
}

func NewHandler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("{{ 'GET ' if route_policy else '' }}/{$}", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		json.NewEncoder(w).Encode(Health())
	})
	mux.HandleFunc("GET /healthz", func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusOK)
	})
	return mux
}
