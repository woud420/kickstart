package main

import (
	"log"
	"net/http"

	"{{ package_name }}/src/api"
)

func main() {
	log.Fatal(http.ListenAndServe(":8080", api.NewHandler()))
}
