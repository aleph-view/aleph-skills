# Using Aleph Skills locally

Download the [Aleph CLI](https://alephview.com/api/cli/aleph). It requires Python 3.9 or later and uses only its standard library. Use Python 3.12 to run the published analysis scripts. On macOS or Linux, place the file on your PATH as `aleph` and make it executable with `chmod +x aleph`. On Windows run `py -3 path/to/aleph` followed by the same arguments.

```sh
aleph skill search "execution cost"
aleph skill show execution-cost-analysis
aleph skill install execution-cost-analysis
aleph skill download execution-cost-analysis --dir downloads
```

Installation creates `.agents/skills/<skill-name>/` in the current project. Use `--dir` or `ALEPH_SKILLS_DIR` for another agent's Skill directory. A website ZIP contains the same directory. Keep the files together. Read the installed SKILL.md offline with `skill show`. For each referenced `skill:<name>`, run `aleph skill install <name>` when needed. The corresponding `script:` and `reference:` IDs refer to files inside that Skill.

## Get data

Set `ALEPH_API_KEY` to the personal key from your Aleph account. The CLI sends data requests over HTTPS to Aleph. MCP and CLI share your plan, balance, result permissions and query IDs. Public Skill discovery and local scripts require no key. Set `ALEPH_API_URL` to override the service origin during development.

```sh
aleph data search "exact input swap quote"
aleph data show onchain:quotes:evm_exact_input
aleph data query --save-dir results '{"method":"rest","dataset_id":"onchain:quotes:evm_exact_input","params":{"network":"ethereum","token_in":"0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48","token_out":"0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2","amount_in_raw":"1000000"}}'
```

Pass the same JSON arguments shown for MCP `query_data`, including the method, dataset ID and params, or custom GraphQL. Use `@request.json` or `-` for a file or stdin. The CLI prints the request UUID to stderr before sending. To retry a query, include that same `request_id` in the original JSON and keep the arguments and save mode identical. Include `research_run` when attaching queries to an existing Research run. New calls get new IDs.

Use `aleph data tables "hourly token prices"` to find tables. For an existing snapshot use `aleph data download <result_id> --dir results`.

## Run the analysis

`--save-dir` downloads the original snapshot as `<result_id>.json`. Keep dependent snapshots in the same directory with their original names. Pass the returned local path wherever the Skill specifies a primary snapshot under `/data/`. Pass the remaining script arguments as documented.

```sh
aleph skill run execution-cost-analysis quote_summary.py results/<result_id>.json
```

To feed one script's output to another, use `aleph skill run --save-dir results <skill> <script.py> ...`. Each local output receives its own snapshot ID. You can also run the installed Python script directly. Supply files from other CLI tools in the input format documented by the selected method. Keep the original provider, network and observation time with external data.
