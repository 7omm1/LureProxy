FROM python:3.13-alpine@sha256:b47659d21a60135f52f162f9a9234784dcef99bdbaf6cd57c8486bfd0eddb29d

# The example server uses only the standard library and installs no packages.
RUN python -m pip uninstall -y pip && rm -rf /usr/local/lib/python3.13/ensurepip
