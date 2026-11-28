version = "2.4.0"

sourceSets { test { resources.srcDir("contracts") } }

tasks.test { useJUnitPlatform() }
